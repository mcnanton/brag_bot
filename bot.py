"""
brag-bot — punto de entrada principal.

Dos modos de ejecución (definido por la variable de entorno BOT_MODE):
  diario   — obtiene mensajes nuevos de Telegram, transcribe audios,
              estructura con IA y guarda en el almacenamiento configurado
  semanal  — envía el recordatorio semanal con prompts de reflexión
"""

import base64
import logging
import os
import random
import sys
import time
import unicodedata

import google.generativeai as genai
import httpx
import yaml
from google.api_core.exceptions import ResourceExhausted

from prompts import (
    MENSAJE_ERROR,
    MENSAJE_EXITO,
    MENSAJE_PROCESANDO,
    MENSAJE_SINTESIS_GUARDADA,
    MENSAJE_SINTESIS_SIN_PERIODO,
    MENSAJE_PERIODO_INVALIDO,
    MENSAJE_PERIODO_SIN_ENTRADAS,
    MENSAJE_COMANDO_DESCONOCIDO,
    MENSAJE_ENTRADA_DEMASIADO_CORTA,
    MENSAJE_ENTRADA_INVALIDA,
    MENSAJE_QUOTA_GEMINI,
    INTRO_SEMANAL,
    PROMPTS,
)
from storage import obtener_backend
from periodo import parsear_periodo, filtrar_entradas_por_periodo

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)


# ── Configuración ─────────────────────────────────────────────────────────────

def cargar_config() -> dict:
    """Carga el archivo config.yml."""
    with open("config.yml") as f:
        return yaml.safe_load(f)


def requerir_env(nombre: str) -> str:
    """Obtiene una variable de entorno o termina el proceso con error claro."""
    valor = os.environ.get(nombre)
    if not valor:
        log.error("La variable de entorno %s no está configurada.", nombre)
        sys.exit(1)
    return valor


# ── Helpers de Telegram ───────────────────────────────────────────────────────

def normalizar_comando(texto: str) -> str:
    """Elimina tildes y pasa a minúsculas para comparación flexible de comandos."""
    sin_tildes = unicodedata.normalize("NFD", texto).encode("ascii", "ignore").decode()
    return sin_tildes.lower()


API_TELEGRAM = "https://api.telegram.org/bot{token}/{metodo}"


def llamar_telegram(token: str, metodo: str, **kwargs) -> dict:
    """Realiza una llamada a la API de Telegram. Lanza excepción en error HTTP."""
    url = API_TELEGRAM.format(token=token, metodo=metodo)
    respuesta = httpx.post(url, json=kwargs, timeout=30)
    if respuesta.is_error:
        log.error("Respuesta de Telegram: %s", respuesta.text)
    respuesta.raise_for_status()
    return respuesta.json()


def enviar_mensaje(token: str, chat_id: str, texto: str) -> None:
    """Envía un mensaje de texto por Telegram como texto plano."""
    llamar_telegram(token, "sendMessage", chat_id=chat_id, text=texto)


def obtener_bytes_archivo(token: str, file_id: str) -> bytes:
    """Descarga un archivo de Telegram en memoria — nunca escribe a disco."""
    info = llamar_telegram(token, "getFile", file_id=file_id)
    ruta = info["result"]["file_path"]
    url = f"https://api.telegram.org/file/bot{token}/{ruta}"
    respuesta = httpx.get(url, timeout=60)
    respuesta.raise_for_status()
    return respuesta.content


# ── Límites y validación de audio ─────────────────────────────────────────────

# Tamaño máximo de audio aceptado: 5 MB
AUDIO_TAMANO_MAXIMO_BYTES = 5 * 1024 * 1024

# Duración máxima de audio aceptada: 3 minutos
AUDIO_DURACION_MAXIMA_SEGUNDOS = 180

# MIME types válidos por tipo de mensaje de Telegram
MIME_TYPES_VALIDOS = {
    "voice": {"audio/ogg", "audio/mpeg", "audio/mp4", "audio/webm"},
    "audio": {"audio/ogg", "audio/mpeg", "audio/mp4", "audio/webm", "audio/wav", "audio/x-wav"},
}

# MIME type por defecto si Telegram no lo informa (voice siempre es ogg)
MIME_TYPE_DEFAULT = {
    "voice": "audio/ogg",
    "audio": "audio/mpeg",
}


def validar_audio(datos_audio: dict, tipo: str) -> tuple[bool, str]:
    """
    Valida un mensaje de audio antes de descargarlo.
    Recibe el dict del campo voice/audio del mensaje de Telegram.
    Devuelve (válido, motivo_rechazo).
    """
    # Validar tamaño
    file_size = datos_audio.get("file_size", 0)
    if file_size > AUDIO_TAMANO_MAXIMO_BYTES:
        mb = file_size / (1024 * 1024)
        return False, f"Audio demasiado grande ({mb:.1f} MB). Máximo: 5 MB."

    # Validar duración si está disponible (Telegram la incluye en voice y audio)
    duracion = datos_audio.get("duration", 0)
    if duracion > AUDIO_DURACION_MAXIMA_SEGUNDOS:
        return False, f"Audio demasiado largo ({duracion}s). Máximo: 3 minutos."

    # Validar MIME type si Telegram lo informa
    mime_type = datos_audio.get("mime_type", "")
    if mime_type and mime_type not in MIME_TYPES_VALIDOS.get(tipo, set()):
        return False, f"Formato de audio no soportado: {mime_type}."

    return True, ""


def inferir_mime_type(datos_audio: dict, tipo: str) -> str:
    """Infiere el MIME type correcto a partir de los metadatos de Telegram."""
    mime_type = datos_audio.get("mime_type", "")
    if mime_type in MIME_TYPES_VALIDOS.get(tipo, set()):
        return mime_type
    return MIME_TYPE_DEFAULT[tipo]


def obtener_actualizaciones(token: str, offset: int | None = None) -> list[dict]:
    """Obtiene los mensajes nuevos desde Telegram."""
    params = {"timeout": 0, "limit": 100}
    if offset is not None:
        params["offset"] = offset
    resultado = llamar_telegram(token, "getUpdates", **params)
    return resultado.get("result", [])


# ── Procesamiento con Gemini ──────────────────────────────────────────────────

# Flash-Lite: 1.000 requests/día gratuitos (vs 20 de Flash), más rápido para clasificación y transcripción
MODELO_GEMINI = "gemini-2.5-flash-lite"

PROMPT_TRANSCRIPCION = """El usuario te envió una nota de voz.
Transcribí el audio con precisión, respetando el idioma original.
Respondé únicamente con la transcripción — sin comentarios ni explicaciones."""

ENTRADA_LONGITUD_MINIMA = 10

PROMPT_ESTRUCTURA = """Sos un asistente que convierte notas en bruto en entradas
para un brag document (documento de logros profesionales).

El usuario te va a mandar texto o una transcripción de nota de voz sobre algo
que logró en el trabajo.

Tu tarea es estructurarlo como una entrada clara y profesional que:
- Describe qué hizo específicamente
- Destaca el impacto o resultado cuando sea posible
- Está escrita en primera persona
- Es concisa (2 a 5 oraciones máximo)
- Mantiene el idioma original del input

Si el texto no parece una nota válida (es incoherente, son símbolos sin sentido,
o no tiene relación con trabajo o logros personales), respondé únicamente con:
ENTRADA_INVALIDA

De lo contrario, respondé únicamente con la entrada estructurada — sin preámbulo ni explicación."""

PROMPT_SINTESIS = """Sos un asistente experto en brag documents, basado en la metodología de Julia Evans.

A continuación tenés las entradas de brag doc del período: {periodo}

{entradas}

Tu tarea es generar un brag document profesional y organizado.

IMPORTANTE: No uses Markdown. No uses **, ##, *, _, ni ningún símbolo de formato.
Usá solo texto plano con esta estructura:

PROYECTOS
- Nombre del proyecto: descripción de lo que hice y el impacto.

COLABORACIÓN Y MENTORÍA
- Item: descripción.

APRENDIZAJES
- Item: descripción.

TRABAJO DIFUSO
- Item: descripción.

FUERA DEL TRABAJO
- Item: descripción.

Omití las secciones que no tengan contenido relevante.
Escribí en primera persona, de forma clara y profesional.
Destacá el impacto de cada logro, no solo la actividad.
Mantené el idioma de las entradas originales."""


def _cliente_gemini() -> genai.GenerativeModel:
    """Inicializa el cliente de Gemini con la API key del entorno."""
    api_key = requerir_env("GEMINI_API_KEY")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(MODELO_GEMINI)


def transcribir_audio(bytes_audio: bytes, mime_type: str = "audio/ogg") -> str:
    """
    Transcribe un audio usando la API de Gemini.
    El audio se procesa en memoria — nunca se escribe a disco.
    Usa el MIME type real del archivo en lugar de asumir siempre ogg.
    """
    modelo = _cliente_gemini()
    parte_audio = {
        "inline_data": {
            "mime_type": mime_type,
            "data": base64.standard_b64encode(bytes_audio).decode("utf-8"),
        }
    }
    respuesta = modelo.generate_content([parte_audio, PROMPT_TRANSCRIPCION])
    return respuesta.text.strip()


def estructurar_entrada(texto_crudo: str) -> str:
    """Usa Gemini para convertir una nota en bruto en una entrada de brag doc."""
    modelo = _cliente_gemini()
    respuesta = modelo.generate_content(
        f"{PROMPT_ESTRUCTURA}\n\nNota del usuario:\n{texto_crudo}"
    )
    return respuesta.text.strip()


def generar_sintesis(entradas: str, periodo: str) -> str:
    """Usa Gemini para generar una síntesis de brag doc a partir de las entradas."""
    modelo = _cliente_gemini()
    prompt = PROMPT_SINTESIS.format(periodo=periodo, entradas=entradas)
    respuesta = modelo.generate_content(prompt)
    return respuesta.text.strip()


# ── Autorización ──────────────────────────────────────────────────────────────

def esta_autorizado(actualizacion: dict, chat_id_permitido: str) -> bool:
    """
    Solo procesa mensajes del chat ID configurado.
    Los demás remitentes se ignoran silenciosamente.
    """
    mensaje = actualizacion.get("message", {})
    chat_id = str(mensaje.get("chat", {}).get("id", ""))
    return chat_id == chat_id_permitido


# ── Modo diario ───────────────────────────────────────────────────────────────

def ejecutar_diario(config: dict) -> None:
    """
    Obtiene los mensajes nuevos de Telegram, los procesa y los guarda.
    Si detecta una instrucción de síntesis, genera y envía el brag doc por Telegram.
    """
    token = requerir_env("TELEGRAM_TOKEN")
    chat_id = requerir_env("TELEGRAM_CHAT_ID")
    nombre_backend = config["almacenamiento"]["backend"]
    backend = obtener_backend(nombre_backend)

    # Cargar el último offset procesado desde el Google Doc
    offset_guardado = backend["leer_offset"]()
    offset = (offset_guardado + 1) if offset_guardado is not None else None
    log.info("Offset cargado desde Google Doc: %s", offset_guardado)

    actualizaciones = obtener_actualizaciones(token, offset)
    log.info("Se obtuvieron %d actualizaciones.", len(actualizaciones))

    ultimo_update_id = None
    for actualizacion in actualizaciones:
        update_id_actual = actualizacion["update_id"]

        if not esta_autorizado(actualizacion, chat_id):
            log.info("Actualización %d ignorada — remitente no autorizado.", update_id_actual)
            # Actualizar offset igualmente — no tiene sentido reprocesar mensajes no autorizados
            ultimo_update_id = update_id_actual
            continue

        mensaje = actualizacion.get("message", {})
        if not mensaje:
            ultimo_update_id = update_id_actual
            continue

        # Ignorar mensajes enviados por el propio bot
        if mensaje.get("from", {}).get("is_bot"):
            ultimo_update_id = update_id_actual
            continue

        try:
            texto_crudo = None
            es_comando_sintesis = False
            periodo_sintesis = None

            # Mensaje de texto
            if "text" in mensaje:
                texto = mensaje["text"]

                # Comando explícito de síntesis — formato: /sintesis [período]
                # Acepta variantes con tilde: /síntesis, /Síntesis, /SINTESIS, etc.
                # Ejemplos: /sintesis últimas dos semanas
                #           /sintesis desde 2026-03-01
                if normalizar_comando(texto).startswith("/sintesis"):
                    periodo_sintesis = texto[texto.index(" "):].strip() if " " in texto else ""
                    if not periodo_sintesis:
                        enviar_mensaje(token, chat_id, MENSAJE_SINTESIS_SIN_PERIODO)
                        ultimo_update_id = update_id_actual
                        continue
                    es_comando_sintesis = True

                elif texto.startswith("/"):
                    # Comando no reconocido — avisar en lugar de ignorar silenciosamente
                    enviar_mensaje(token, chat_id, MENSAJE_COMANDO_DESCONOCIDO)
                    ultimo_update_id = update_id_actual
                    continue

                else:
                    texto_crudo = texto

            # Nota de voz o archivo de audio — siempre se trata como entrada
            elif "voice" in mensaje or "audio" in mensaje:
                tipo = "voice" if "voice" in mensaje else "audio"
                datos_audio = mensaje[tipo]

                # Validar antes de descargar
                valido, motivo = validar_audio(datos_audio, tipo)
                if not valido:
                    enviar_mensaje(token, chat_id, f"No pude procesar el audio: {motivo}")
                    log.warning("Audio rechazado para actualización %d: %s", update_id_actual, motivo)
                    ultimo_update_id = update_id_actual
                    continue

                enviar_mensaje(token, chat_id, MENSAJE_PROCESANDO)
                mime_type = inferir_mime_type(datos_audio, tipo)
                bytes_audio = obtener_bytes_archivo(token, datos_audio["file_id"])
                texto_crudo = transcribir_audio(bytes_audio, mime_type)
                log.info("Audio transcripto para actualización %d (mime: %s).", update_id_actual, mime_type)

            else:
                ultimo_update_id = update_id_actual
                continue

            if es_comando_sintesis:
                # Acción sensible disparada por comando explícito del usuario — no por LLM
                log.info("Comando /sintesis recibido para período: %s", periodo_sintesis)

                # Parsear el período a fechas concretas
                rango = parsear_periodo(periodo_sintesis)
                if rango is None:
                    enviar_mensaje(token, chat_id, MENSAJE_PERIODO_INVALIDO)
                    log.info("Período no reconocido: %s", periodo_sintesis)
                    ultimo_update_id = update_id_actual
                    continue

                inicio, fin = rango
                log.info("Período parseado: %s → %s", inicio, fin)

                # Filtrar entradas por rango de fechas antes de llamar a Gemini
                todas_las_entradas = backend["leer_entradas"]()
                entradas_filtradas = filtrar_entradas_por_periodo(todas_las_entradas, inicio, fin)

                if not entradas_filtradas:
                    enviar_mensaje(token, chat_id, MENSAJE_PERIODO_SIN_ENTRADAS.format(
                        inicio=inicio.strftime("%d/%m/%Y"),
                        fin=fin.strftime("%d/%m/%Y"),
                    ))
                    log.info("Sin entradas para el período %s → %s.", inicio, fin)
                    ultimo_update_id = update_id_actual
                    continue

                sintesis = generar_sintesis(entradas_filtradas, periodo_sintesis)

                LIMITE = 4000
                if len(sintesis) <= LIMITE:
                    enviar_mensaje(token, chat_id, sintesis)
                else:
                    partes = [sintesis[i:i+LIMITE] for i in range(0, len(sintesis), LIMITE)]
                    for parte in partes:
                        enviar_mensaje(token, chat_id, parte)
                        time.sleep(0.5)

                backend["guardar_sintesis"](sintesis, periodo_sintesis)
                enviar_mensaje(token, chat_id, MENSAJE_SINTESIS_GUARDADA)
                log.info("Síntesis enviada y guardada para período: %s", periodo_sintesis)

            elif texto_crudo:
                # Capa 1 — validar longitud mínima antes de llamar a Gemini
                if len(texto_crudo.strip()) < ENTRADA_LONGITUD_MINIMA:
                    enviar_mensaje(token, chat_id, MENSAJE_ENTRADA_DEMASIADO_CORTA)
                    log.info("Actualización %d rechazada — entrada demasiado corta (%d chars).", update_id_actual, len(texto_crudo.strip()))
                    ultimo_update_id = update_id_actual
                    continue

                # Capa 2 — Gemini estructura la entrada y puede rechazarla
                entrada_estructurada = estructurar_entrada(texto_crudo)
                if entrada_estructurada.strip().upper() == "ENTRADA_INVALIDA":
                    enviar_mensaje(token, chat_id, MENSAJE_ENTRADA_INVALIDA)
                    log.info("Actualización %d rechazada por Gemini — entrada inválida.", update_id_actual)
                    ultimo_update_id = update_id_actual
                    continue

                backend["guardar_entrada"](entrada_estructurada)
                enviar_mensaje(token, chat_id, MENSAJE_EXITO)
                log.info("Actualización %d procesada y guardada.", update_id_actual)

            # Solo actualizar el offset si el procesamiento fue exitoso
            ultimo_update_id = update_id_actual

        except ResourceExhausted:
            log.warning("Cupo de Gemini agotado al procesar actualización %d.", update_id_actual)
            enviar_mensaje(token, chat_id, MENSAJE_QUOTA_GEMINI)
            # No actualizamos el offset — el mensaje se reintentará en la próxima corrida

        except Exception:
            log.exception("Error al procesar actualización %d.", update_id_actual)
            enviar_mensaje(token, chat_id, MENSAJE_ERROR)
            # No actualizamos el offset — el mensaje se reintentará en la próxima corrida

        time.sleep(0.5)

    # Guardar el offset del último update en el Google Doc
    if ultimo_update_id is not None:
        backend["guardar_offset"](ultimo_update_id)
        log.info("Offset guardado en Google Doc: %d.", ultimo_update_id)
    else:
        log.info("Sin actualizaciones nuevas.")


# ── Modo semanal ──────────────────────────────────────────────────────────────

def ejecutar_semanal(config: dict) -> None:
    """Envía un conjunto de prompts aleatorios de las categorías configuradas."""
    token = requerir_env("TELEGRAM_TOKEN")
    chat_id = requerir_env("TELEGRAM_CHAT_ID")

    cantidad = config["prompts"].get("cantidad_semanal", 3)
    categorias = config["prompts"].get("categorias", list(PROMPTS.keys()))

    pool = []
    for cat in categorias:
        if cat in PROMPTS:
            pool.extend(PROMPTS[cat])

    seleccionados = random.sample(pool, min(cantidad, len(pool)))

    texto = INTRO_SEMANAL
    for i, prompt in enumerate(seleccionados, 1):
        texto += f"{i}) {prompt}\n\n"

    enviar_mensaje(token, chat_id, texto)
    log.info("Recordatorio semanal enviado con %d prompts.", len(seleccionados))


# ── Punto de entrada ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    modo = os.environ.get("BOT_MODE", "").lower()
    if modo not in ("diario", "semanal"):
        log.error("BOT_MODE debe ser 'diario' o 'semanal'. Recibido: '%s'", modo)
        sys.exit(1)

    config = cargar_config()

    if modo == "diario":
        ejecutar_diario(config)
    elif modo == "semanal":
        ejecutar_semanal(config)