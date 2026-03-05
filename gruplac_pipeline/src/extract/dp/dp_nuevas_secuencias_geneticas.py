# dp_nuevas_secuencias_geneticas.py
# ------------------------------------------------------------
# Extrae tabla DP:
# "Nuevas secuencias genéticas"
#
# CSV:
# sesion,subcategoria,nombre_grupo,titulo,anio,mes,ciudad,
# base_datos_registro,url,institucion_certificadora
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

OUT_CSV = OUT_DIR / "dp_nuevas_secuencias_geneticas.csv"

SESION = "Divulgación pública de la ciencia"
TARGET_TABLE_TITLE = "Nuevas secuencias genéticas"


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


def clean_val(v: str) -> str:
    v = (v or "").strip()
    if v.lower() == "null":
        return ""
    return v


def extract_group_name_from_filename(p: Path) -> str:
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
        if norm_text(hdr_text) == TARGET_NORM:
            return tb
    return None


def parse_td(td_html: str) -> dict:
    raw = unescape(td_html or "")

    # subcategoria desde strong: "1. Nueva secuencia genética:"
    subcategoria = ""
    m_strong = re.search(r"<strong>\s*\d+\.\s*(.*?)\s*:\s*</strong>", raw, flags=re.I | re.S)
    if m_strong:
        subcategoria = clean_text(m_strong.group(1))
    else:
        # fallback: cualquier strong
        m_any = re.search(r"<strong>\s*(.*?)\s*</strong>", raw, flags=re.I | re.S)
        if m_any:
            subcategoria = clean_text(m_any.group(1)).rstrip(":").strip()

    # titulo después del </strong>
    titulo = ""
    m_title = re.search(r"</strong>\s*([^<]+)", raw, flags=re.I | re.S)
    if m_title:
        titulo = clean_text(m_title.group(1))

    text = clean_text(raw)

    # Año / Mes / Ciudad
    anio = ""
    mes = ""
    ciudad = ""
    m_meta = re.search(
        r"Año:\s*(\d{4})\s*,\s*Mes:\s*([0-9]{1,2})\s*,\s*Ciudad:\s*([^,]+)",
        text,
        flags=re.I,
    )
    if m_meta:
        anio = m_meta.group(1).strip()
        mes = m_meta.group(2).strip()
        ciudad = m_meta.group(3).strip()
    else:
        m_anio = re.search(r"Año:\s*(\d{4})", text, flags=re.I)
        if m_anio:
            anio = m_anio.group(1).strip()
        m_mes = re.search(r"Mes:\s*([0-9]{1,2})", text, flags=re.I)
        if m_mes:
            mes = m_mes.group(1).strip()
        m_ci = re.search(r"Ciudad:\s*([^,]+)", text, flags=re.I)
        if m_ci:
            ciudad = m_ci.group(1).strip()

    # Base de datos / URL / Institución certificadora
    base_datos = ""
    url = ""
    institucion = ""

    m_bd = re.search(r"Base de datos donde está incluido el registro:\s*([^,]+)", text, flags=re.I)
    if m_bd:
        base_datos = m_bd.group(1).strip()

    m_url = re.search(r"Sitio web\s*\(URL\)\s*:\s*([^,]+)", text, flags=re.I)
    if m_url:
        url = m_url.group(1).strip()

    m_inst = re.search(r"Institución certificadora:\s*(.*)$", text, flags=re.I)
    if m_inst:
        institucion = m_inst.group(1).strip()

    return {
        "subcategoria": clean_val(subcategoria),
        "titulo": clean_val(titulo),
        "anio": clean_val(anio),
        "mes": clean_val(mes),
        "ciudad": clean_val(ciudad),
        "base_datos_registro": clean_val(base_datos),
        "url": clean_val(url),
        "institucion_certificadora": clean_val(institucion),
    }


def extract_items(table_html: str) -> list[dict]:
    rows: list[dict] = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue
        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue
        item = parse_td(tds[1])
        if item.get("titulo") or item.get("anio"):
            rows.append(item)
    return rows


# ========= MAIN =========
def build_csv() -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fieldnames = [
        "sesion",
        "subcategoria",
        "nombre_grupo",
        "titulo",
        "anio",
        "mes",
        "ciudad",
        "base_datos_registro",
        "url",
        "institucion_certificadora",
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

        items = extract_items(table_html)
        if not items:
            continue

        for it in items:
            all_rows.append(
                {
                    "sesion": SESION,
                    "subcategoria": it.get("subcategoria", ""),
                    "nombre_grupo": nombre_grupo,
                    "titulo": it.get("titulo", ""),
                    "anio": it.get("anio", ""),
                    "mes": it.get("mes", ""),
                    "ciudad": it.get("ciudad", ""),
                    "base_datos_registro": it.get("base_datos_registro", ""),
                    "url": it.get("url", ""),
                    "institucion_certificadora": it.get("institucion_certificadora", ""),
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(all_rows)

    print(f"✅ OK -> {OUT_CSV} | rows={len(all_rows)} | extracted_at={extracted_at}")


if __name__ == "__main__":
    build_csv()