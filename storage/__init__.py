"""
Backends de almacenamiento para brag-bot.

Para agregar un nuevo backend:
1. Crear storage/tu_backend.py con guardar_entrada(), guardar_sintesis(),
   leer_entradas(), leer_offset() y guardar_offset()
2. Registrarlo en BACKENDS abajo
3. Configurar backend: "tu_backend" en config.yml
"""

from storage.google_docs import guardar_entrada as _gdocs_guardar
from storage.google_docs import guardar_sintesis as _gdocs_guardar_sintesis
from storage.google_docs import leer_entradas as _gdocs_leer
from storage.google_docs import leer_offset as _gdocs_leer_offset
from storage.google_docs import guardar_offset as _gdocs_guardar_offset

BACKENDS = {
    "google_docs": {
        "guardar_entrada": _gdocs_guardar,
        "guardar_sintesis": _gdocs_guardar_sintesis,
        "leer_entradas": _gdocs_leer,
        "leer_offset": _gdocs_leer_offset,
        "guardar_offset": _gdocs_guardar_offset,
    },
}


def obtener_backend(nombre: str) -> dict:
    """Devuelve el backend de almacenamiento por nombre."""
    if nombre not in BACKENDS:
        raise ValueError(
            f"Backend de almacenamiento desconocido: '{nombre}'. "
            f"Disponibles: {list(BACKENDS.keys())}"
        )
    return BACKENDS[nombre]