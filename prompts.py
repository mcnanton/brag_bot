"""
Prompts basados en la plantilla de brag document de Julia Evans.
https://jvns.ca/blog/brag-documents/

Editá libremente — estas son las preguntas que se envían en los recordatorios semanales.
"""

PROMPTS = {
    "proyectos": [
        "¿En qué proyectos trabajaste esta semana? ¿Cuál fue tu contribución específica?",
        "¿Hubo algún insight o decisión técnica importante que tomaste? ¿Cuál fue el impacto?",
        "¿Qué proyectos avanzaste? ¿Podés adjuntarle un número al impacto? (usuarios, tiempo ahorrado, etc.)",
        "¿Completaste o lanzaste algo esta semana? ¿Qué resultado tuvo?",
    ],
    "colaboracion": [
        "¿Ayudaste a alguien con un problema esta semana? ¿A quién y en qué?",
        "¿Mentoreaste o guiaste a alguien, aunque sea brevemente?",
        "¿Escribiste algo útil para el equipo — documentación, notas de reunión, un email claro?",
        "¿Hiciste algún code review importante o respondiste preguntas técnicas?",
        "¿Contribuiste a mejorar algún proceso del equipo?",
    ],
    "aprendizajes": [
        "¿Qué aprendiste esta semana? Puede ser técnico, de producto, o interpersonal.",
        "¿Hay alguna habilidad que estés desarrollando activamente? ¿Cómo vas?",
        "¿Leíste, escuchaste o viste algo que te cambió la perspectiva sobre tu trabajo?",
        "¿Qué harías diferente si pudieras repetir algo de esta semana?",
    ],
    "trabajo_difuso": [
        "¿Hiciste algo difícil de cuantificar pero importante? (mejorar la cultura, reducir deuda técnica, etc.)",
        "¿Mejoraste algo que nadie iba a notar pero que hacía el trabajo más fácil?",
        "¿Participaste en algo que beneficia al equipo o empresa más allá de tu proyecto directo?",
    ],
    "fuera_del_trabajo": [
        "¿Escribiste algo público esta semana? (blog, post, tweet técnico)",
        "¿Contribuiste a algún proyecto open source o comunidad?",
        "¿Hay algún logro personal del que te sentís orgullosa/o esta semana?",
    ],
}

FORMATOS_SINTESIS = (
    "Formatos aceptados:\n"
    "/sintesis ultima semana\n"
    "/sintesis ultimas tres semanas\n"
    "/sintesis ultimo mes\n"
    "/sintesis ultimos dos meses\n"
    "/sintesis enero\n"
    "/sintesis enero 2025\n"
    "/sintesis desde 2026-01-01\n"
    "/sintesis desde 2026-01-01 hasta 2026-03-01"
)

# Encabezado del recordatorio semanal
# Incluye instrucciones sobre cómo pedir una síntesis
INTRO_SEMANAL = (
    "📝 Recordatorio semanal de brag doc\n\n"
    "Tomá 5 minutos para reflexionar sobre tu semana. "
    "Respondé lo que quieras por texto o audio — tus respuestas se van a procesar "
    "y guardar en tu doc mañana a la mañana.\n\n"
    "💡 Tip: cuando quieras generar tu brag doc usá el comando /sintesis.\n\n"
    + FORMATOS_SINTESIS + "\n\n"
)

MENSAJE_QUOTA_GEMINI = (
    "⚠️ Se agotó el cupo diario de la API de Gemini.\n"
    "Tu mensaje se va a reprocesar mañana automáticamente."
)
MENSAJE_ENTRADA_DEMASIADO_CORTA = (
    "✏️ Tu nota es demasiado corta para guardar.\n"
    "Contame un poco más sobre lo que querés registrar."
)
MENSAJE_ENTRADA_INVALIDA = (
    "🤔 No pude interpretar eso como una nota de brag doc.\n"
    "Intentá describir algo que hiciste o lograste, aunque sea brevemente."
)
MENSAJE_PROCESANDO = "⏳ Procesando tu entrada..."
MENSAJE_EXITO = "✅ Guardado en tu brag doc."
MENSAJE_ERROR = "❌ Algo salió mal procesando tu mensaje. Intentá de nuevo más tarde."
MENSAJE_SINTESIS_GUARDADA = "✅ Síntesis guardada en tu Google Doc."
MENSAJE_SINTESIS_SIN_PERIODO = (
    "📅 ¿De qué período querés la síntesis?\n\n"
    + FORMATOS_SINTESIS
)
MENSAJE_PERIODO_INVALIDO = (
    "❓ No reconocí ese formato de período.\n\n"
    + FORMATOS_SINTESIS
)
MENSAJE_PERIODO_SIN_ENTRADAS = (
    "📭 No encontré entradas entre el {inicio} y el {fin}."
)
MENSAJE_COMANDO_DESCONOCIDO = (
    "❓ No reconozco ese comando.\n\n"
    "Comandos disponibles:\n"
    "/sintesis [período] — genera tu brag doc\n\n"
    + FORMATOS_SINTESIS
)