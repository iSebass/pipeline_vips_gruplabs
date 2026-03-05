# apsc_fortalecimiento_cadenas_productivas.py
# ------------------------------------------------------------
# Extrae la tabla APSC:
# "Proceso de Apropiación Social del Conocimiento para el fortalecimiento de cadenas productivas"
#
# Salida CSV:
# seccion,nombre_grupo,item_num,nombre_proyecto,nombre_proceso,anio,medio_verificacion,licencia,source_url,extracted_at
# ------------------------------------------------------------

from __future__ import annotations

import csv
import re
import unicodedata
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

# ========= CONFIG =========
HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/apsc")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "apsc_fortalecimiento_cadenas_productivas.csv"

TARGET_TABLE_TITLE = (
    "Proceso de Apropiación Social del Conocimiento para el fortalecimiento de cadenas productivas"
)

# ========= HELPERS =========

def norm_text(s: str) -> str:
    s = unescape(s or "")
    s = re.sub(r"\s+", " ", s).strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s

TARGET_NORM = norm_text(TARGET_TABLE_TITLE)

def strip_tags(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html or "")

def extract_group_name_from_filename(p: Path) -> str:
    name = p.stem
    name = re.sub(r"^\d+", "", name)  # quita prefijo tipo 01
    name = name.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name

def guess_source_url(html: str) -> str:
    m = re.search(r"visualiza/visualizagr\.jsp\?nro=(\d+)", html)
    if m:
        nro = m.group(1)
        return f"https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={nro}"
    return ""

def find_target_table(html: str) -> str | None:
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
        # tolerante: basta con que contenga el título normalizado
        if TARGET_NORM in norm_text(hdr_text):
            return tb
    return None

def _clean_text(td_html: str) -> str:
    text = unescape(strip_tags(td_html))
    text = re.sub(r"\s+", " ", text).strip()
    return text

def parse_item_block(td_html: str) -> dict:
    """
    En cada item el TD trae:
      - "N. Nombre del proceso: ..."
      - "Fecha de presentación: Año: 2023, Mes: Enero, medio de verificación: <URL>"
      - "Licencia Creative Commons u Open Data Commons del contenido: ..."
      - "Tipo de formato: PDF (.pdf),"
      - "Nombre del proyecto: ..."
    """
    text = _clean_text(td_html)

    # item_num: soporta "1.", "1.-"
    item_num = ""
    m_num = re.search(r"^\s*(\d+)\s*[\.\-]\s*", text)
    if m_num:
        item_num = m_num.group(1).strip()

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
        # fallback si cambia el orden
        m_proc2 = re.search(
            r"Nombre del proceso:\s*(.*?)(?:Fecha de presentaci[oó]n:|Licencia|Nombre del proyecto:|$)",
            text,
            flags=re.I,
        )
        if m_proc2:
            nombre_proceso = m_proc2.group(1).strip()

    # anio
    anio = ""
    m_anio = re.search(r"Año:\s*(\d{4})", text, flags=re.I)
    if m_anio:
        anio = m_anio.group(1).strip()

    # medio_verificacion (normalmente URL)
    medio_verificacion = ""
    m_mv = re.search(
        r"medio de verificaci[oó]n:\s*(.*?)(?:\s*Licencia|\s*Tipo de formato|\s*Nombre del proyecto:|$)",
        text,
        flags=re.I,
    )
    if m_mv:
        medio_verificacion = m_mv.group(1).strip().rstrip(",")

    # licencia: soporta el label largo
    licencia = ""
    m_lic = re.search(
        r"Licencia(?:\s+Creative\s+Commons\s+u\s+Open\s+Data\s+Commons\s+del\s+contenido)?\s*:\s*(.*?)(?:\s*Tipo de formato|\s*Nombre del proyecto:|$)",
        text,
        flags=re.I,
    )
    if m_lic:
        licencia = m_lic.group(1).strip().rstrip(",")

    # nombre_proyecto
    nombre_proyecto = ""
    m_proj = re.search(r"Nombre del proyecto:\s*(.*)$", text, flags=re.I)
    if m_proj:
        nombre_proyecto = m_proj.group(1).strip().rstrip(",")

    return {
        "item_num": item_num,
        "nombre_proyecto": nombre_proyecto,
        "nombre_proceso": nombre_proceso,
        "anio": anio,
        "medio_verificacion": medio_verificacion,
        "licencia": licencia,
    }

def extract_items_from_table(table_html: str) -> list[dict]:
    rows: list[dict] = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        # indicador de item
        if re.search(r"Nombre del proceso", tr, flags=re.I) is None:
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        item = parse_item_block(tds[1])

        # filtra basura
        if item.get("nombre_proceso") or item.get("nombre_proyecto") or item.get("anio"):
            rows.append(item)

    return rows

# ========= MAIN =========

def build_csv() -> None:
    extracted_at = datetime.now(timezone.utc).isoformat()

    fieldnames = [
        "seccion",
        "nombre_grupo",
        "item_num",
        "nombre_proyecto",
        "nombre_proceso",
        "anio",
        "medio_verificacion",
        "licencia",
        "source_url",
        "extracted_at",
    ]

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe HTML_DIR: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay .html en: {HTML_DIR.resolve()}")

    all_rows: list[dict] = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        nombre_grupo = extract_group_name_from_filename(f)
        source_url = guess_source_url(html)

        table_html = find_target_table(html)
        if not table_html:
            continue

        items = extract_items_from_table(table_html)
        for it in items:
            all_rows.append(
                {
                    "seccion": TARGET_TABLE_TITLE,
                    "nombre_grupo": nombre_grupo,
                    "item_num": it.get("item_num", ""),
                    "nombre_proyecto": it.get("nombre_proyecto", ""),
                    "nombre_proceso": it.get("nombre_proceso", ""),
                    "anio": it.get("anio", ""),
                    "medio_verificacion": it.get("medio_verificacion", ""),
                    "licencia": it.get("licencia", ""),
                    "source_url": source_url,
                    "extracted_at": extracted_at,
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(all_rows)

    print(f"✅ OK -> {OUT_CSV} | rows={len(all_rows)}")

if __name__ == "__main__":
    build_csv()