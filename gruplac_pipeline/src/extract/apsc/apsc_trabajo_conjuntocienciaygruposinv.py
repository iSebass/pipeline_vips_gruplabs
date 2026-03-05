# apsc_trabajo_conjuntocienciaygruposinv.py
# ------------------------------------------------------------
# Recorre TODOS los HTML de grupos (aunque la tabla esté vacía)
# y genera SOLO 1 CSV:
#   - 1 fila por ítem encontrado en la tabla objetivo.
#
# Si un grupo NO tiene la tabla o la tabla está vacía:
#   - simplemente NO genera filas para ese grupo (silencioso).
#
# Tabla objetivo (encabezado exacto):
# "Productos de apropiación social del conocimiento resultado del trabajo conjunto
#  entre un Centro de Ciencia y un grupo de investigación"
# ------------------------------------------------------------

from __future__ import annotations

import csv
import re
from datetime import datetime
from html import unescape
from pathlib import Path
import unicodedata

# ========= CONFIG =========
HTML_DIR = Path("data/raw/grupos_detalle")  # carpeta con los HTML de grupos
OUT_DIR = Path("data/clean/apsc")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "apsc_trabajo_conjuntocienciaygruposinv.csv"

TARGET_TABLE_TITLE = (
    "Productos de apropiación social del conocimiento resultado del trabajo conjunto "
    "entre un Centro de Ciencia y un grupo de investigación"
)

# ========= HELPERS =========

def norm_text(s: str) -> str:
    """Normaliza: html entities -> texto, lower, colapsa espacios, quita tildes."""
    s = unescape(s or "")
    s = re.sub(r"\s+", " ", s).strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s

TARGET_NORM = norm_text(TARGET_TABLE_TITLE)

def strip_tags(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html or "")

def extract_group_name_from_filename(p: Path) -> str:
    """
    Ej:
      01DERECHO_CULTURA_Y_SOCIEDAD.html -> DERECHO CULTURA Y SOCIEDAD
      09GRUPO_DE_INVESTIGACION_...html  -> GRUPO DE INVESTIGACION ...
    """
    name = p.stem
    name = re.sub(r"^\d+\s*", "", name)  # quita prefijo "01 " si existe
    name = re.sub(r"^\d+", "", name)     # quita "01" pegado
    name = name.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name

def guess_source_url(html: str) -> str:
    """
    Intenta sacar la URL del grupo desde el HTML:
    visualiza/visualizagr.jsp?nro=00000000002167
    """
    m = re.search(r"visualiza/visualizagr\.jsp\?nro=(\d+)", html)
    if m:
        nro = m.group(1)
        return f"https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={nro}"
    return ""

def find_target_table(html: str) -> str | None:
    """
    Retorna el HTML de la tabla objetivo si la encuentra, si no None.
    """
    tables = re.findall(r"(<table\b[^>]*>.*?</table>)", html, flags=re.I | re.S)
    for tb in tables:
        hdr = re.search(
            r"<td[^>]*class=['\"]celdaEncabezado['\"][^>]*colspan=['\"]2['\"][^>]*>(.*?)</td>",
            tb,
            flags=re.I | re.S,
        )
        if not hdr:
            continue
        hdr_text = strip_tags(hdr.group(1))
        if norm_text(hdr_text) == TARGET_NORM:
            return tb
    return None

def parse_item_block(td_html: str) -> dict:
    """
    Extrae campos desde el TD largo del item.
    """
    text = unescape(strip_tags(td_html))
    text = re.sub(r"\s+", " ", text).strip()

    # item_num
    m_num = re.search(r"^\s*(\d+)\.\s*Nombre del proceso:\s*", text, flags=re.I)
    item_num = m_num.group(1) if m_num else ""

    # nombre_proceso
    nombre_proceso = ""
    m_proc = re.search(
        r"Nombre del proceso:\s*(.*?)\s*Fecha de presentaci[oó]n:",
        text,
        flags=re.I,
    )
    if m_proc:
        nombre_proceso = m_proc.group(1).strip()
    else:
        m_proc2 = re.search(
            r"Nombre del proceso:\s*(.*?)(?:Licencia|Nombre del proyecto:|$)",
            text,
            flags=re.I,
        )
        if m_proc2:
            nombre_proceso = m_proc2.group(1).strip()

    # Fecha: Año, Mes, medio de verificación
    anio = ""
    mes = ""
    medio_verificacion = ""

    m_fecha = re.search(
        r"Fecha de presentaci[oó]n:\s*Año:\s*(\d{4})\s*,\s*Mes:\s*([^,]+)\s*,\s*medio de verificaci[oó]n:\s*([^\s]+)",
        text,
        flags=re.I,
    )
    if m_fecha:
        anio = m_fecha.group(1).strip()
        mes = m_fecha.group(2).strip()
        medio_verificacion = m_fecha.group(3).strip()
    else:
        m_anio = re.search(r"Año:\s*(\d{4})", text, flags=re.I)
        if m_anio:
            anio = m_anio.group(1).strip()
        m_mes = re.search(r"Mes:\s*([^,]+)", text, flags=re.I)
        if m_mes:
            mes = m_mes.group(1).strip()
        m_mv = re.search(r"medio de verificaci[oó]n:\s*([^\s]+)", text, flags=re.I)
        if m_mv:
            medio_verificacion = m_mv.group(1).strip()

    # nombre_proyecto
    nombre_proyecto = ""
    m_proj = re.search(r"Nombre del proyecto:\s*(.*)$", text, flags=re.I)
    if m_proj:
        nombre_proyecto = m_proj.group(1).strip().rstrip(",")

    return {
        "item_num": item_num,
        "nombre_proceso": nombre_proceso,
        "nombre_proyecto": nombre_proyecto,
        "anio": anio,
        "mes": mes,
        "medio_verificacion": medio_verificacion,
    }

def extract_items_from_table(table_html: str) -> list[dict]:
    """
    Extrae items de la tabla: cada item está en el 2do <td> del <tr>.
    """
    rows = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        if re.search(r"Nombre del proceso", tr, flags=re.I) is None:
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        td_content = tds[1]
        item = parse_item_block(td_content)

        # guarda si hay algo mínimo
        if item.get("nombre_proceso") or item.get("nombre_proyecto") or item.get("anio"):
            rows.append(item)

    return rows

# ========= MAIN =========

def build_csv():
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Header final (el que tú quieres)
    fieldnames = [
        "seccion",
        "nombre_grupo",
        "item_num",
        "nombre_proceso",
        "nombre_proyecto",
        "anio",
        "mes",
        "medio_verificacion",
        "source_url",
        "extracted_at",
    ]

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe HTML_DIR: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay .html en: {HTML_DIR.resolve()}")

    all_rows = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        nombre_grupo = extract_group_name_from_filename(f)
        source_url = guess_source_url(html)

        table_html = find_target_table(html)
        if not table_html:
            continue  # grupo sin esa tabla

        items = extract_items_from_table(table_html)
        if not items:
            continue  # tabla existe pero vacía

        for it in items:
            all_rows.append({
                "seccion": TARGET_TABLE_TITLE,
                "nombre_grupo": nombre_grupo,
                "item_num": it.get("item_num", ""),
                "nombre_proceso": it.get("nombre_proceso", ""),
                "nombre_proyecto": it.get("nombre_proyecto", ""),
                "anio": it.get("anio", ""),
                "mes": it.get("mes", ""),
                "medio_verificacion": it.get("medio_verificacion", ""),
                "source_url": source_url,
                "extracted_at": extracted_at,
            })

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(all_rows)

    print(f"✅ OK -> {OUT_CSV} | rows={len(all_rows)}")

if __name__ == "__main__":
    build_csv()