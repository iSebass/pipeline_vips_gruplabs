# src/extract/dp/dp_desarrollo_web_raw_dual.py
# ------------------------------------------------------------
# Extrae la tabla DP:
# "Desarrollo web"
#
# Como NO conocemos estructura, sacamos RAW doble:
# - raw_text: texto limpio (sin tags)
# - raw_html: html original del TD del ítem (sin tocar)
#
# CSV:
# sesion,subcategoria,nombre_grupo,item_index,raw_text,raw_html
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

OUT_CSV = OUT_DIR / "dp_desarrollo_web_raw_dual.csv"

SESION = "Divulgación pública de la ciencia"
SUBCATEGORIA = "Desarrollo web"
TARGET_TABLE_TITLE = "Desarrollo web"


# ========= HELPERS =========
def norm_text(s: str) -> str:
    s = unescape(s or "")
    s = re.sub(r"\s+", " ", s).strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s


TARGET_NORM = norm_text(TARGET_TABLE_TITLE)


def extract_group_name_from_filename(p: Path) -> str:
    # 01DERECHO_CULTURA_Y_SOCIEDAD.html -> DERECHO CULTURA Y SOCIEDAD
    name = p.stem
    name = re.sub(r"^\d+\s*", "", name)
    name = re.sub(r"^\d+", "", name)
    name = name.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name


def strip_tags(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html or "")


def clean_text(html: str) -> str:
    # 1) quitar tags
    txt = unescape(strip_tags(html))
    # 2) normalizar espacios
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def clean_header_text(raw_hdr_html: str) -> str:
    # Para comparar encabezados robustamente
    return clean_text(raw_hdr_html)


def find_target_table(html: str) -> str | None:
    """
    Encuentra el <table> que tenga como encabezado (celdaEncabezado) 'Desarrollo web'.
    Copia exacta del patrón de tus scripts.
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
        hdr_text = clean_header_text(hdr.group(1))
        if norm_text(hdr_text) == TARGET_NORM:
            return tb
    return None


def extract_items_raw_dual(table_html: str) -> list[dict]:
    """
    Intenta extraer items desde filas <tr>.
    Como no sabemos estructura, aplicamos heurísticas:
      - Cada <tr> que NO sea encabezado
      - Tomamos td[1] si existe (como tus scripts)
      - Si no existe td[1], tomamos td[0]
      - Guardamos raw_html del td y raw_text limpiado
    """
    rows: list[dict] = []

    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if not tds:
            continue

        # Preferimos td[1] (patrón Gruplac típico)
        td_html = ""
        if len(tds) >= 2:
            td_html = tds[1]
        else:
            td_html = tds[0]

        raw_html = unescape(td_html or "").strip()
        raw_text = clean_text(raw_html)

        # Filtro mínimo: que tenga algo
        if not raw_text and not raw_html:
            continue

        rows.append({"raw_text": raw_text, "raw_html": raw_html})

    return rows


# ========= MAIN =========
def build_csv() -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fieldnames = [
        "sesion",
        "subcategoria",
        "nombre_grupo",
        "item_index",
        "raw_text",
        "raw_html",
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

        items = extract_items_raw_dual(table_html)

        for i, it in enumerate(items, start=1):
            all_rows.append(
                {
                    "sesion": SESION,
                    "subcategoria": SUBCATEGORIA,
                    "nombre_grupo": nombre_grupo,
                    "item_index": i,
                    "raw_text": it.get("raw_text", ""),
                    "raw_html": it.get("raw_html", ""),
                }
            )

    # Siempre escribimos (aunque quede en 0) para auditar cobertura
    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(all_rows)

    print(f"✅ OK -> {OUT_CSV} | rows={len(all_rows)} | extracted_at={extracted_at}")


if __name__ == "__main__":
    build_csv()