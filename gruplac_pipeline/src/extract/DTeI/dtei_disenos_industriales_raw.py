# extract-DTeI/dtei_disenos_industriales_raw.py
from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ---------------- CONFIG ----------------
SESION = "Desarrollo Tecnológico e Innovación"
TABLE_TITLE = "Diseños industriales"

HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/DTeI")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dtei_disenos_industriales_raw.csv"


# -------------- HELPERS ----------------
def strip_tags(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html or "")

def clean_text(html: str) -> str:
    txt = unescape(strip_tags(html))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt

def guess_source_url(html: str) -> str:
    m = re.search(r"visualiza/visualizagr\.jsp\?nro=(\d+)", html)
    if m:
        nro = m.group(1)
        return f"https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={nro}"
    return ""

def find_table_by_header(html: str, title: str) -> str | None:
    """
    Retorna el HTML de la tabla cuyo encabezado celdaEncabezado coincide con `title`.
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
        header_text = clean_text(hdr.group(1))
        if header_text.strip().lower() == title.strip().lower():
            return tb
    return None

def extract_items_raw(table_html: str) -> list[tuple[str, str]]:
    """
    Devuelve lista de (item_num, informacion_completa) tomando TODO el bloque del 2do TD.
    """
    out: list[tuple[str, str]] = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)

    for tr in trs:
        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        info = clean_text(tds[1])
        if not info:
            continue

        # item_num si viene como "1.", "1.-", etc.
        item_num = ""
        m = re.search(r"^\s*(\d+)\s*[\.\-]\s*", info)
        if m:
            item_num = m.group(1).strip()

        # evita filas “ruido” muy cortas (encabezados vacíos, etc.)
        if len(info) < 8:
            continue

        out.append((item_num, info))

    return out


# ---------------- MAIN ----------------
def build_csv() -> None:
    extracted_at = datetime.now(timezone.utc).isoformat()

    fieldnames = ["sesion", "item_num", "informacion_completa", "source_url", "extracted_at"]

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay HTML en: {HTML_DIR.resolve()}")

    rows = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        source_url = guess_source_url(html)

        table_html = find_table_by_header(html, TABLE_TITLE)
        if not table_html:
            continue

        items = extract_items_raw(table_html)
        for item_num, info in items:
            rows.append(
                {
                    "sesion": SESION,
                    "item_num": item_num,
                    "informacion_completa": info,
                    "source_url": source_url,
                    "extracted_at": extracted_at,
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print(f"✅ OK -> {OUT_CSV} | rows={len(rows)}")


if __name__ == "__main__":
    build_csv()