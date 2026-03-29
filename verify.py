"""
Script de verificación de configuración inicial.

Corre una vez después de configurar los secrets para confirmar
que todo está conectado correctamente. No escribe ni modifica nada.

Resultados en el log de GitHub Actions. Si todo pasa, manda
un mensaje de confirmación por Telegram.
"""

import json
import logging
import os
import sys

import google.generativeai as genai
import httpx

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

PASOS = 5
ok = True


def paso(n: int, nombre: str, resultado: bool, detalle: str = "") -> bool:
    estado = "OK" if resultado else "FALLO"
    sufijo = f" — {detalle}" if detalle else ""
    log.info("[%d/%d] %-35s %s%s", n, PASOS, nombre, estado, sufijo)
    return resultado


def requerir_env(nombre: str) -> str | None:
    valor = os.environ.get(nombre)
    if not valor:
        log.error("Secret %s no está configurado.", nombre)
    return valor


# ── 1. Telegram token ─────────────────────────────────────────────────────────

token = requerir_env("TELEGRAM_TOKEN")
if token:
    try:
        r = httpx.get(f"https://api.telegram.org/bot{token}/getMe", timeout=10)
        data = r.json()
        nombre_bot = data.get("result", {}).get("username", "")
        ok &= paso(1, "TELEGRAM_TOKEN", r.status_code == 200 and data.get("ok"), nombre_bot)
    except Exception as e:
        ok &= paso(1, "TELEGRAM_TOKEN", False, str(e))
else:
    ok &= paso(1, "TELEGRAM_TOKEN", False, "no configurado")

# ── 2. Telegram chat ID ───────────────────────────────────────────────────────

chat_id = requerir_env("TELEGRAM_CHAT_ID")
if chat_id and token:
    try:
        r = httpx.post(
            f"https://api.telegram.org/bot{token}/getUpdates",
            json={"timeout": 0, "limit": 1},
            timeout=10,
        )
        ok &= paso(2, "TELEGRAM_CHAT_ID", r.status_code == 200, chat_id)
    except Exception as e:
        ok &= paso(2, "TELEGRAM_CHAT_ID", False, str(e))
else:
    ok &= paso(2, "TELEGRAM_CHAT_ID", False, "no configurado")

# ── 3. Gemini API key ─────────────────────────────────────────────────────────

gemini_key = requerir_env("GEMINI_API_KEY")
if gemini_key:
    try:
        genai.configure(api_key=gemini_key)
        modelo = genai.GenerativeModel("gemini-2.5-flash-lite")
        respuesta = modelo.generate_content("Respondé solo con: OK")
        ok &= paso(3, "GEMINI_API_KEY", bool(respuesta.text), "conexión OK")
    except Exception as e:
        ok &= paso(3, "GEMINI_API_KEY", False, str(e))
else:
    ok &= paso(3, "GEMINI_API_KEY", False, "no configurado")

# ── 4. Google Service Account ─────────────────────────────────────────────────

sa_json = requerir_env("GOOGLE_SERVICE_ACCOUNT_JSON")
servicio_docs = None
if sa_json:
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        info = json.loads(sa_json)
        creds = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/documents"]
        )
        servicio_docs = build("docs", "v1", credentials=creds, cache_discovery=False)
        email = info.get("client_email", "")
        ok &= paso(4, "GOOGLE_SERVICE_ACCOUNT_JSON", True, email)
    except Exception as e:
        ok &= paso(4, "GOOGLE_SERVICE_ACCOUNT_JSON", False, str(e))
else:
    ok &= paso(4, "GOOGLE_SERVICE_ACCOUNT_JSON", False, "no configurado")

# ── 5. Google Doc ID ──────────────────────────────────────────────────────────

doc_id = requerir_env("GOOGLE_DOC_ID")
if doc_id and servicio_docs:
    try:
        from googleapiclient.errors import HttpError
        doc = servicio_docs.documents().get(documentId=doc_id).execute()
        titulo = doc.get("title", "")
        ok &= paso(5, "GOOGLE_DOC_ID", True, f'"{titulo}"')
    except HttpError as e:
        detalle = "doc no encontrado o sin acceso" if e.status_code == 404 else str(e)
        ok &= paso(5, "GOOGLE_DOC_ID", False, detalle)
    except Exception as e:
        ok &= paso(5, "GOOGLE_DOC_ID", False, str(e))
else:
    ok &= paso(5, "GOOGLE_DOC_ID", False, "no configurado o service account inválida")

# ── Resultado final ───────────────────────────────────────────────────────────

if ok:
    log.info("Todos los checks pasaron. Enviando confirmación por Telegram...")
    try:
        httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": "✅ brag-bot configurado correctamente. ¡Todo listo!",
            },
            timeout=10,
        )
        log.info("Mensaje enviado.")
    except Exception as e:
        log.error("No se pudo enviar el mensaje de confirmación: %s", e)
else:
    log.error("Algunos checks fallaron. Revisá los errores arriba y corregí los secrets.")
    sys.exit(1)
