# dp_informes_tecnicos.py
# ------------------------------------------------------------
# Extrae la tabla DP:
# "Informes técnicos"
#
# Salida CSV:
# sesion,subcategoria,nombre de grupo,titulo,año,idioma,ciudad,disponibilidad,institucion,numero contrato
# ------------------------------------------------------------

from __future__ import annotations

import csv
import re
import unicodedata
from datetime import datetime
from html import unescape
from pathlib import Path


# ========= CONFIG =========
HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/dp")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dp_informes_tecnicos.csv"

SESION = "Divulgación pública de la ciencia"
TARGET_TABLE_TITLE = "Informes técnicos"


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


def clean_text(html: str) -> str:
    txt = unescape(strip_tags(html))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def extract_group_name_from_filename(p: Path) -> str:
    # 01DERECHO_CULTURA_Y_SOCIEDAD.html -> DERECHO CULTURA Y SOCIEDAD
    name = p.stem
    name = re.sub(r"^\d+\s*", "", name)
    name = re.sub(r"^\d+", "", name)
    name = name.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name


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
        hdr_text = clean_text(hdr.group(1))
        if TARGET_NORM == norm_text(hdr_text):
            return tb
    return None


def parse_informe_td(td_html: str) -> dict:
    """
    TD típico:
      <strong>1. Informe técnico:</strong> Título...
      <br> Año: 2018, Mes: 5, Idioma: Español, Ciudad: TULUÁ
      <br> Disponibilidad: Restringido, Número de páginas: 1,
           Número del contrato: PD18123, Institución en la cual prestó el servicio: ...
    """
    raw = unescape(td_html or "")

    # item_num + subcategoria desde el <strong>...</strong>
    item_num = ""
    subcategoria = ""
    m_strong = re.search(r"<strong>\s*(\d+)\s*[\.\-]?\s*(.*?)\s*:\s*</strong>", raw, flags=re.I | re.S)
    if m_strong:
        item_num = m_strong.group(1).strip()
        subcategoria = clean_text(m_strong.group(2)).strip()
    else:
        # fallback: por si viene sin strong
        txt = clean_text(raw)
        m_alt = re.search(r"^\s*(\d+)\s*[\.\-]\s*([^:]+)\s*:", txt)
        if m_alt:
            item_num = m_alt.group(1).strip()
            subcategoria = m_alt.group(2).strip()

    # título: texto inmediatamente después del </strong>
    titulo = ""
    m_title = re.search(r"</strong>\s*([^<]+)", raw, flags=re.I | re.S)
    if m_title:
        titulo = clean_text(m_title.group(1)).strip()

    text = clean_text(raw)

    # año, idioma, ciudad
    anio = ""
    idioma = ""
    ciudad = ""
    m_meta = re.search(
        r"Año:\s*(\d{4})\s*,\s*Mes:\s*[^,]*\s*,\s*Idioma:\s*([^,]+)\s*,\s*Ciudad:\s*([^,]+)",
        text,
        flags=re.I,
    )
    if m_meta:
        anio = m_meta.group(1).strip()
        idioma = m_meta.group(2).strip()
        ciudad = m_meta.group(3).strip()
    else:
        m_anio = re.search(r"Año:\s*(\d{4})", text, flags=re.I)
        if m_anio:
            anio = m_anio.group(1).strip()
        m_id = re.search(r"Idioma:\s*([^,]+)", text, flags=re.I)
        if m_id:
            idioma = m_id.group(1).strip()
        m_ci = re.search(r"Ciudad:\s*([^,]+)", text, flags=re.I)
        if m_ci:
            ciudad = m_ci.group(1).strip()

    # disponibilidad, contrato, institución
    disponibilidad = ""
    numero_contrato = ""
    institucion = ""

    m_disp = re.search(r"Disponibilidad:\s*([^,]+)", text, flags=re.I)
    if m_disp:
        disponibilidad = m_disp.group(1).strip()

    m_ct = re.search(r"Número del contrato:\s*([^,]*)", text, flags=re.I)
    if m_ct:
        numero_contrato = m_ct.group(1).strip()

    m_inst = re.search(r"Institución en la cual prestó el servicio:\s*(.*)$", text, flags=re.I)
    if m_inst:
        institucion = m_inst.group(1).strip()

    return {
        "item_num": item_num,
        "subcategoria": subcategoria,
        "titulo": titulo,
        "año": anio,
        "idioma": idioma,
        "ciudad": ciudad,
        "disponibilidad": disponibilidad,
        "institucion": institucion,
        "numero contrato": numero_contrato,
    }


def extract_items_from_table(table_html: str) -> list[dict]:
    rows: list[dict] = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        # filtra solo filas con "Informe técnico"
        if re.search(r"Informe\s*t[eé]cnico", tr, flags=re.I) is None:
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        td_content = tds[1]
        item = parse_informe_td(td_content)

        # guarda si hay algo mínimo
        if item.get("titulo") or item.get("año") or item.get("subcategoria"):
            rows.append(item)

    return rows


# ========= MAIN =========
def build_csv():
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fieldnames = [
        "sesion",
        "subcategoria",
        "nombre de grupo",
        "titulo",
        "año",
        "idioma",
        "ciudad",
        "disponibilidad",
        "institucion",
        "numero contrato",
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

        table_html = find_target_table(html)
        if not table_html:
            continue

        items = extract_items_from_table(table_html)
        if not items:
            continue

        for it in items:
            all_rows.append(
                {
                    "sesion": SESION,
                    "subcategoria": it.get("subcategoria", ""),
                    "nombre de grupo": nombre_grupo,
                    "titulo": it.get("titulo", ""),
                    "año": it.get("año", ""),
                    "idioma": it.get("idioma", ""),
                    "ciudad": it.get("ciudad", ""),
                    "disponibilidad": it.get("disponibilidad", ""),
                    "institucion": it.get("institucion", ""),
                    "numero contrato": it.get("numero contrato", ""),
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(all_rows)

    print(f"✅ OK -> {OUT_CSV} | rows={len(all_rows)} | extracted_at={extracted_at}")


if __name__ == "__main__":
    build_csv()