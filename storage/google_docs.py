"""
Backend de almacenamiento: Google Docs.

Usa una Service Account con permisos mínimos:
- Solo necesita acceso de Editor al documento específico.
- No tiene acceso al resto de tu Google Drive.

Instrucciones de configuración en README.md.

Estructura del documento:
  [BRAG-BOT METADATA — NO EDITAR]
  TIPO:OFFSET
  <update_id>
  [FIN METADATA]

  --- (contenido del usuario a partir de acá) ---
  TIPO:ENTRADA
  YYYY-MM-DD
  ...
"""

import json
import os
from datetime import datetime

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


PERMISOS = ["https://www.googleapis.com/auth/documents"]

METADATA_INICIO = "[BRAG-BOT METADATA — NO EDITAR]"
METADATA_FIN = "[FIN METADATA]"


def _obtener_servicio():
    """Construye el cliente de la API de Google Docs desde el secret de la service account."""
    credenciales_raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    if not credenciales_raw:
        raise EnvironmentError("El secret GOOGLE_SERVICE_ACCOUNT_JSON no está configurado.")

    info = json.loads(credenciales_raw)
    creds = service_account.Credentials.from_service_account_info(info, scopes=PERMISOS)
    return build("docs", "v1", credentials=creds, cache_discovery=False)


def _leer_texto_completo(servicio, doc_id: str) -> tuple[str, dict]:
    """
    Lee el doc y devuelve (texto_completo, doc).
    Centraliza la lectura para no hacer dos llamadas a la API cuando no es necesario.
    """
    doc = servicio.documents().get(documentId=doc_id).execute()
    texto = ""
    for elemento in doc["body"]["content"]:
        if "paragraph" in elemento:
            for parte in elemento["paragraph"].get("elements", []):
                if "textRun" in parte:
                    texto += parte["textRun"].get("content", "")
    return texto, doc


# ── Offset ────────────────────────────────────────────────────────────────────

def _extraer_bloque_metadata(texto: str) -> tuple[int, int] | None:
    """
    Busca el bloque de metadata en el texto del doc.
    Devuelve (inicio, fin) como índices de caracteres, o None si no existe.
    fin incluye el \\n final del bloque si existe.
    """
    inicio = texto.find(METADATA_INICIO)
    if inicio == -1:
        return None
    fin = texto.find(METADATA_FIN, inicio)
    if fin == -1:
        return None
    fin += len(METADATA_FIN)
    # incluir el \\n final si existe
    if fin < len(texto) and texto[fin] == "\n":
        fin += 1
    return inicio, fin


def leer_offset() -> int | None:
    """
    Lee el último update_id procesado desde el bloque de metadata del Google Doc.
    Devuelve None si no existe o no es parseable (primera ejecución).
    """
    doc_id = os.environ.get("GOOGLE_DOC_ID")
    if not doc_id:
        raise EnvironmentError("El secret GOOGLE_DOC_ID no está configurado.")

    servicio = _obtener_servicio()
    try:
        texto, _ = _leer_texto_completo(servicio, doc_id)
    except HttpError as e:
        raise RuntimeError(f"Error al leer el Google Doc (HTTP {e.status_code}).") from e

    rango = _extraer_bloque_metadata(texto)
    if rango is None:
        return None

    bloque = texto[rango[0]:rango[1]]
    for linea in bloque.splitlines():
        linea = linea.strip()
        if linea.isdigit():
            return int(linea)
    return None


def guardar_offset(update_id: int) -> None:
    """
    Persiste el último update_id procesado en el bloque de metadata del Google Doc.
    Si el bloque ya existe lo reemplaza; si no existe lo inserta al inicio del doc.
    """
    doc_id = os.environ.get("GOOGLE_DOC_ID")
    if not doc_id:
        raise EnvironmentError("El secret GOOGLE_DOC_ID no está configurado.")

    servicio = _obtener_servicio()
    bloque_nuevo = f"{METADATA_INICIO}\nTIPO:OFFSET\n{update_id}\n{METADATA_FIN}\n\n"

    try:
        texto, _ = _leer_texto_completo(servicio, doc_id)
        rango = _extraer_bloque_metadata(texto)

        if rango is not None:
            inicio_char, fin_char = rango
            # Reemplazar el bloque existente: borrar + insertar
            # Los índices de Google Docs son 1-based
            solicitudes = [
                {
                    "deleteContentRange": {
                        "range": {
                            "startIndex": inicio_char + 1,
                            "endIndex": fin_char + 1,
                        }
                    }
                },
                {
                    "insertText": {
                        "location": {"index": inicio_char + 1},
                        "text": bloque_nuevo,
                    }
                },
            ]
        else:
            # Primera vez — insertar al inicio del doc (índice 1)
            solicitudes = [
                {
                    "insertText": {
                        "location": {"index": 1},
                        "text": bloque_nuevo,
                    }
                }
            ]

        servicio.documents().batchUpdate(
            documentId=doc_id,
            body={"requests": solicitudes},
        ).execute()

    except HttpError as e:
        raise RuntimeError(f"Error al guardar offset en Google Doc (HTTP {e.status_code}).") from e


# ── Entradas y síntesis ───────────────────────────────────────────────────────

def _insertar_al_final(servicio, doc_id: str, contenido: str) -> None:
    """Inserta texto al final del documento. Uso interno."""
    doc = servicio.documents().get(documentId=doc_id).execute()
    indice_final = doc["body"]["content"][-1]["endIndex"] - 1
    servicio.documents().batchUpdate(
        documentId=doc_id,
        body={"requests": [{"insertText": {"location": {"index": indice_final}, "text": contenido}}]},
    ).execute()


def guardar_entrada(entrada: str) -> None:
    """
    Agrega una nueva entrada al Google Doc.
    La entrada incluye la fecha actual y se separa con una línea divisoria.
    """
    doc_id = os.environ.get("GOOGLE_DOC_ID")
    if not doc_id:
        raise EnvironmentError("El secret GOOGLE_DOC_ID no está configurado.")

    servicio = _obtener_servicio()
    fecha = datetime.now().strftime("%Y-%m-%d")
    contenido = f"\n---\nTIPO:ENTRADA\n{fecha}\n\n{entrada.strip()}\n"

    try:
        _insertar_al_final(servicio, doc_id, contenido)

    except HttpError as e:
        raise RuntimeError(f"Error al escribir en Google Doc (HTTP {e.status_code}).") from e


def guardar_sintesis(sintesis: str, periodo: str) -> None:
    """
    Guarda una síntesis en el Google Doc con su marcador propio.
    Las síntesis se excluyen automáticamente al leer entradas para futuras síntesis.
    """
    doc_id = os.environ.get("GOOGLE_DOC_ID")
    if not doc_id:
        raise EnvironmentError("El secret GOOGLE_DOC_ID no está configurado.")

    servicio = _obtener_servicio()
    fecha = datetime.now().strftime("%Y-%m-%d")
    contenido = f"\n---\nTIPO:SINTESIS\n{fecha}\n{periodo}\n\n{sintesis.strip()}\n"

    try:
        _insertar_al_final(servicio, doc_id, contenido)

    except HttpError as e:
        raise RuntimeError(f"Error al guardar síntesis en Google Doc (HTTP {e.status_code}).") from e


def leer_entradas() -> str:
    """
    Lee el contenido del Google Doc y devuelve solo las entradas diarias.
    Filtra las síntesis y el bloque de metadata usando marcadores estructurados.
    Solo se devuelven bloques cuya primera línea no vacía sea exactamente "TIPO:ENTRADA".
    """
    doc_id = os.environ.get("GOOGLE_DOC_ID")
    if not doc_id:
        raise EnvironmentError("El secret GOOGLE_DOC_ID no está configurado.")

    servicio = _obtener_servicio()

    try:
        texto, _ = _leer_texto_completo(servicio, doc_id)

        # Eliminar el bloque de metadata antes de parsear entradas
        rango = _extraer_bloque_metadata(texto)
        if rango is not None:
            texto = texto[:rango[0]] + texto[rango[1]:]

        bloques = texto.split("---")
        entradas = []
        for bloque in bloques:
            bloque = bloque.strip()
            if not bloque:
                continue
            primera_linea = next(
                (l.strip() for l in bloque.splitlines() if l.strip()), ""
            )
            if primera_linea == "TIPO:ENTRADA":
                entradas.append(bloque)

        return "\n\n---\n\n".join(entradas).strip()

    except HttpError as e:
        raise RuntimeError(f"Error al leer el Google Doc (HTTP {e.status_code}).") from e