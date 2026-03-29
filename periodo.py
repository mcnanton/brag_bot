"""
Parseo de períodos para el comando /sintesis y filtrado de entradas por fecha.

Formatos aceptados (insensibles a tildes y mayúsculas):
  enero                            → enero del año actual
  enero 2025                       → enero 2025
  ultima semana                    → últimos 7 días
  ultimas tres semanas             → últimos 21 días
  ultimas 10 semanas               → últimos 70 días
  ultimo mes                       → mes calendario anterior
  ultimos dos meses                → últimos 2 meses calendario
  ultimos 6 meses                  → últimos 6 meses calendario
  desde 2026-01-01                 → desde esa fecha hasta hoy
  desde 2026-01-01 hasta 2026-03-01  → rango exacto
"""

import re
import unicodedata
from datetime import date, timedelta


# ── Normalización ─────────────────────────────────────────────────────────────

def _norm(texto: str) -> str:
    """Elimina tildes y pasa a minúsculas."""
    sin_tildes = unicodedata.normalize("NFD", texto).encode("ascii", "ignore").decode()
    return sin_tildes.lower().strip()


# ── Nombres de meses ──────────────────────────────────────────────────────────

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}

# Palabras numéricas hasta doce — también acepta dígitos directamente
NUMEROS = {
    "un": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4,
    "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
    "diez": 10, "once": 11, "doce": 12,
}


def _parsear_cantidad(texto: str) -> int | None:
    """Convierte una palabra numérica o dígito a entero. Devuelve None si no reconoce."""
    if texto.isdigit():
        return int(texto)
    return NUMEROS.get(texto)


def _ultimo_dia_mes(anio: int, mes: int) -> date:
    """Devuelve el último día del mes dado."""
    if mes == 12:
        return date(anio + 1, 1, 1) - timedelta(days=1)
    return date(anio, mes + 1, 1) - timedelta(days=1)


def _restar_meses(fecha: date, n: int) -> date:
    """Resta n meses a una fecha, ajustando el día si es necesario."""
    mes = fecha.month - n
    anio = fecha.year
    while mes <= 0:
        mes += 12
        anio -= 1
    ultimo = _ultimo_dia_mes(anio, mes).day
    dia = min(fecha.day, ultimo)
    return date(anio, mes, dia)


# ── Parser principal ──────────────────────────────────────────────────────────

def parsear_periodo(texto: str) -> tuple[date, date] | None:
    """
    Intenta parsear el período en texto libre.
    Devuelve (fecha_inicio, fecha_fin) o None si no reconoce el formato.
    fecha_fin es siempre inclusiva.
    """
    hoy = date.today()
    t = _norm(texto)

    # "desde YYYY-MM-DD hasta YYYY-MM-DD"
    m = re.fullmatch(r"desde (\d{4}-\d{2}-\d{2}) hasta (\d{4}-\d{2}-\d{2})", t)
    if m:
        try:
            return date.fromisoformat(m.group(1)), date.fromisoformat(m.group(2))
        except ValueError:
            return None

    # "desde YYYY-MM-DD"
    m = re.fullmatch(r"desde (\d{4}-\d{2}-\d{2})", t)
    if m:
        try:
            return date.fromisoformat(m.group(1)), hoy
        except ValueError:
            return None

    # "ultim(o|a|os|as) [cantidad] (semana|semanas|mes|meses)"
    # Dos patrones: con cantidad explícita, o singular sin cantidad
    m = re.fullmatch(r"(?:los |las |el )?ultim[oa]s? (\w+) (semanas?|meses?)", t)
    if m:
        cantidad = _parsear_cantidad(m.group(1))
        if cantidad is None:
            return None
        unidad = m.group(2)
        if "semana" in unidad:
            return hoy - timedelta(days=7 * cantidad), hoy
        else:
            inicio = _restar_meses(hoy.replace(day=1), cantidad)
            fin = hoy.replace(day=1) - timedelta(days=1)
            return inicio, fin

    m = re.fullmatch(r"(?:la |el )?ultim[oa] (semana|mes)", t)
    if m:
        unidad = m.group(1)
        if unidad == "semana":
            return hoy - timedelta(days=7), hoy
        else:
            fin = hoy.replace(day=1) - timedelta(days=1)
            return fin.replace(day=1), fin

    # "mes" o "mes YYYY"
    for nombre, numero in MESES.items():
        if t == nombre:
            return date(hoy.year, numero, 1), _ultimo_dia_mes(hoy.year, numero)
        m = re.fullmatch(rf"{nombre} (\d{{4}})", t)
        if m:
            anio = int(m.group(1))
            try:
                return date(anio, numero, 1), _ultimo_dia_mes(anio, numero)
            except ValueError:
                return None

    return None


# ── Filtrado de entradas ──────────────────────────────────────────────────────

def filtrar_entradas_por_periodo(entradas_raw: str, inicio: date, fin: date) -> str:
    """
    Recibe el texto completo de entradas (ya filtrado por TIPO:ENTRADA)
    y devuelve solo las que caen dentro del rango [inicio, fin].

    Formato esperado de cada bloque:
        TIPO:ENTRADA
        YYYY-MM-DD
        contenido...
    """
    bloques = entradas_raw.split("---")
    seleccionados = []

    for bloque in bloques:
        bloque = bloque.strip()
        if not bloque:
            continue

        lineas = [l.strip() for l in bloque.splitlines() if l.strip()]
        # lineas[0] es "TIPO:ENTRADA", lineas[1] debería ser la fecha
        if len(lineas) < 2:
            continue

        try:
            fecha_entrada = date.fromisoformat(lineas[1])
        except ValueError:
            continue

        if inicio <= fecha_entrada <= fin:
            seleccionados.append(bloque)

    return "\n\n---\n\n".join(seleccionados).strip()