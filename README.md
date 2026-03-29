# brag-bot 🎯

Un bot de Telegram para mantener tu [brag document](https://jvns.ca/blog/brag-documents/) (Julia Evans, 2019).

Mandá una nota de voz o texto cuando trabajes en algo que valga la pena recordar. 

Todos los viernes el bot te manda preguntas para reflexionar sobre tu semana laboral. 
Todo se estructura con IA y se guarda en un Google Doc.

**Sin costo** — usa GitHub Actions como infraestructura y la API gratuita de Gemini (ver detalles debajo). 

---

## Cómo funciona

- **Diario** (08:00 UTC): GitHub Actions obtiene tus mensajes de Telegram, transcribe los audios con Gemini, estructura las entradas con Gemini, y las agrega a tu Google Doc.
- **Semanal** (viernes 17:00 UTC): El bot te manda 3 preguntas de reflexión aleatorias basadas en la plantilla de Julia Evans.
- **En cualquier momento**: Mandá una nota de voz o texto al bot y se procesará al día siguiente.

---

## Por qué este bot y no otras herramientas

Existen herramientas que se integran con GitHub, Jira, Google Calendar u otras para extraer logros automáticamente. 
El problema es que esas herramientas capturan actividad, no impacto, y además te atan a un stack específico:si no usás Jira o GitHub, o si trabajás en proyectos con herramientas distintas, el sistema se rompe.

Este bot parte de la idea opuesta: **vos sabés mejor que cualquier herramienta qué fue importante**. La captura es intencional y en lenguaje natural.
La contrapartida es que requiere el hábito de registrar. El recordatorio semanal existe exactamente para eso.

---

## Diseño y alcance

**Esta app está diseñada para uso individual.** 

Si quisieras desplegarlo para múltiples personas necesitarías cambios arquitecturales importantes que van mucho más allá de este proyecto.
En su estado actual, hacer fork y configurar tu propia instancia es la forma correcta de adoptarlo.

---

## Privacidad

Este bot envía el contenido de tus mensajes (texto y audio) a la API de Gemini de Google para procesarlos. Antes de usarlo, tené en cuenta:

- **Tus notas van a servidores de Google** — cada mensaje que mandás al bot se procesa en la infraestructura de Google
- **Tier gratuito**: según los términos de servicio de Google, los datos enviados en el tier gratuito pueden usarse para mejorar sus modelos
- **Tier pago (billing activado)**: Google se compromete a no usar los datos para entrenar modelos — si tu trabajo involucra información sensible, activar billing es lo recomendable
- **Información confidencial**: si trabajás con datos confidenciales o tu empresa tiene políticas sobre el uso de servicios de IA externos, consultá con tu área legal antes de usar el bot
- **Google Doc**: el documento donde se guardan tus entradas es tuyo y está en tu Google Drive — Google no lo comparte con terceros

---

## Configuración

### 1. Crear tu bot de Telegram

1. Abrí Telegram y escribile a [@BotFather](https://t.me/BotFather)
2. Enviá `/newbot` y seguí las instrucciones
3. Elegí un username único — los usernames de bots son globales en Telegram, como dominios. Cada persona que adopte este proyecto necesita su propio bot con su propio username.
4. Copiá el **token del bot** — lo vas a necesitar después
5. Obtené tu **chat ID**: escribile a [@userinfobot](https://t.me/userinfobot) y copiá tu ID

### 2. Configurar Google Docs

1. Entrá a [Google Cloud Console](https://console.cloud.google.com)
2. Creá un proyecto nuevo (o usá uno existente)
3. Habilitá la **Google Docs API**
4. Andá a **IAM & Admin → Service Accounts** → Crear service account
5. No le asignes roles (solo necesita acceso a un documento específico)
6. Creá una clave JSON y descargála
7. Creá un Google Doc nuevo para tu brag document
8. Compartí el doc con el email de la service account (acceso de Editor)
9. Copiá el **ID del documento** desde la URL: `docs.google.com/document/d/TU_DOC_ID/edit`

### 3. Obtener tu API key de Gemini

1. Andá a [aistudio.google.com](https://aistudio.google.com)
2. Iniciá sesión con tu cuenta de Google
3. Clic en **Get API key → Create API key**
4. Copiá la key 

### 4. Hacer fork de este repo

Hacé fork de este repositorio a tu cuenta de GitHub.

### 5. Configurar GitHub Actions Secrets

Andá a tu repo → **Settings → Secrets and variables → Actions → New repository secret**

Agregá todos los siguientes:

| Nombre del secret | Valor |
|---|---|
| `TELEGRAM_TOKEN` | El token del bot de BotFather |
| `TELEGRAM_CHAT_ID` | Tu chat ID de @userinfobot |
| `GEMINI_API_KEY` | Tu API key de Google AI Studio |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | El contenido completo del archivo JSON de la service account |
| `GOOGLE_DOC_ID` | El ID del documento desde la URL de Google Docs |

### 6. Personalizar (opcional)

Editá `config.yml` para cambiar:
- Qué categorías de prompts incluir
- Cuántos prompts por recordatorio semanal

Editá `prompts.py` para agregar, eliminar o reescribir las preguntas de reflexión.

### 7. Iniciar la conversación con el bot

Antes de que el bot pueda mandarte mensajes, Telegram requiere que vos le escribas primero:

1. Buscá tu bot en Telegram por el username que le diste en BotFather
2. Escribile `/start` o cualquier mensaje
3. A partir de ahí el bot puede contactarte

**Si salteas este paso, el workflow va a fallar con "chat not found".**

### 8. Verificar la configuración

Una vez configurados todos los secrets, corré el workflow de verificación para confirmar que todo está conectado correctamente antes de usar el bot:

Andá a **Actions → Verificar configuración → Run workflow**

El workflow chequea cada componente en orden y te manda un mensaje por Telegram si todo está bien:

```
[1/5] TELEGRAM_TOKEN ................... OK — tu_bot
[2/5] TELEGRAM_CHAT_ID ................. OK — 123456789
[3/5] GEMINI_API_KEY ................... OK — conexión OK
[4/5] GOOGLE_SERVICE_ACCOUNT_JSON ...... OK — bot@proyecto.iam.gserviceaccount.com
[5/5] GOOGLE_DOC_ID .................... OK — "Brag Document"
```

Si algún check falla, el log muestra exactamente cuál y por qué.

---

## Uso

El bot es **asincrónico** — recibe tus mensajes en cualquier momento pero los procesa una vez por día. No esperes respuesta inmediata.

- **Nota de voz**: Grabá y mandá cuando quieras — se transcribe y guarda al día siguiente
- **Texto**: Escribí lo que se te ocurra — se estructura y guarda al día siguiente
- **Prompts semanales**: Cada viernes recibís preguntas de reflexión — respondé cuando puedas, tus respuestas se procesan a la mañana siguiente

El flujo típico es:
1. El viernes a la tarde recibís los prompts
2. Respondés ese día, el sábado, o cuando tengas 5 minutos
3. Al día siguiente tu brag doc se actualiza solo

### Generar una síntesis

Cuando necesités tu brag doc real — antes de una performance review, una conversación con tu jefe, o para actualizar tu CV — usá el comando `/sintesis` seguido del período:

```
/sintesis ultima semana
/sintesis ultimas tres semanas
/sintesis ultimo mes
/sintesis ultimos dos meses
/sintesis enero
/sintesis enero 2025
/sintesis desde 2026-03-01
/sintesis desde 2026-01-01 hasta 2026-03-01
```

Al día siguiente el bot te manda la síntesis por Telegram, organizada en secciones (Proyectos, Colaboración, Aprendizajes, etc.) según la metodología de Julia Evans, y la guarda automáticamente en tu Google Doc.

---

## Notas de seguridad

- Todas las credenciales se guardan como GitHub Actions Secrets — nunca en el código ni en el repo
- El bot solo responde a tu `TELEGRAM_CHAT_ID` configurado — los demás remitentes se ignoran silenciosamente
- Los audios se procesan en memoria
- Las dependencias están fijadas a versiones específicas en `requirements.txt`

---

## Estimación de costos

| Servicio | Costo |
|---|---|
| GitHub Actions | Gratis (2.000 min/mes incluidos) |
| Gemini API | Ver detalle abajo |
| Google Docs API | Gratis |

**Gemini API:** Google ofrece un tier gratuito con límites diarios de requests. Para uso normal del bot (1-2 mensajes por día) debería alcanzar. Sin embargo, estos límites son bajos, poco documentados y Google los ha reducido sin previo aviso en el pasado.

Si agotás el cupo diario el bot va a fallar hasta que se resetee a medianoche (hora del Pacífico). Para evitar esto podés activar billing en Google Cloud — pasás al tier pago donde el costo para este volumen de uso sería menos de $0.10 por mes.

Para activar billing: [Google Cloud Console](https://console.cloud.google.com) → seleccioná el proyecto → **Facturación**.

---

## Créditos

Preguntas de reflexión basadas en la [plantilla de brag document](https://jvns.ca/blog/brag-documents/) de Julia Evans.