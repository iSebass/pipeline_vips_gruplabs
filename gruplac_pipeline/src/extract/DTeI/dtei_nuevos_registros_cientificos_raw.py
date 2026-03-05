from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ---------------- CONFIG ----------------
SESION = "Desarrollo Tecnológico e Innovación"
TABLE_TITLE = "Nuevos registros científicos"

HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/DTeI")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dtei_nuevos_registros_cientificos_raw.csv"


# -------------- HELPERS ----------------
_BR_RE = re.compile(r"(?i)<br\s*/?>")
_TAG_RE = re.compile(r"<[^>]+>")


def clean_text_preserve_breaks(html: str) -> str:
    """Convierte <br> a saltos de línea y limpia tags sin destruir líneas."""
    if html is None:
        return ""
    html = unescape(html)
    html = _BR_RE.sub("\n", html)
    html = _TAG_RE.sub(" ", html)

    lines = []
    for ln in html.split("\n"):
        ln = re.sub(r"\s+", " ", ln).strip()
        if ln:
            lines.append(ln)
    return "\n".join(lines)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def guess_source_url(html: str) -> str:
    m = re.search(r"visualiza/visualizagr\.jsp\?nro=(\d+)", html)
    if m:
        return f"https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={m.group(1)}"
    return ""


def nombre_grupo_from_filename(p: Path) -> str:
    name = p.stem.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name


def find_table_by_exact_header(html: str, title: str) -> str | None:
    """Retorna el HTML de la tabla cuyo celdaEncabezado coincide exactamente con title."""
    tables = re.findall(r"(<table\b[^>]*>.*?</table>)", html, flags=re.I | re.S)
    for tb in tables:
        hdr = re.search(
            r"<td[^>]*class=['\"]celdaEncabezado['\"][^>]*colspan=['\"]2['\"][^>]*>(.*?)</td>",
            tb,
            flags=re.I | re.S,
        )
        if not hdr:
            continue
        header_txt = clean_text_preserve_breaks(hdr.group(1))
        if norm(header_txt) == norm(title):
            return tb
    return None


def con_contrato_from_td1(td1_html: str) -> str:
    if re.search(r"chulo_1\.jpg", td1_html, flags=re.I):
        return "1"
    if re.search(r"chulo_0\.jpg", td1_html, flags=re.I):
        return "0"
    return ""


def extract_items_raw(table_html: str) -> list[dict]:
    """
    Extrae items por TR:
      td[0] -> chulo (si existe)
      td[1] -> texto del item (raw_plana)
    """
    out = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)

    for tr in trs:
        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        raw_plana = clean_text_preserve_breaks(tds[1])
        if not raw_plana:
            continue

        # opcional: intenta detectar item_num si empieza con "1.-" / "1."
        first_line = raw_plana.split("\n", 1)[0]
        item_num = ""
        m = re.match(r"^\s*(\d+)\s*[\.\-]", first_line)
        if m:
            item_num = m.group(1)

        # filtra ruido mínimo
        if len(raw_plana) < 5:
            continue

        out.append(
            {
                "item_num": item_num,
                "raw_plana": raw_plana,
                "con_contrato": con_contrato_from_td1(tds[0]),
            }
        )

    return out


# ---------------- MAIN ----------------
def build_csv() -> None:
    extracted_at = datetime.now(timezone.utc).isoformat()

    fieldnames = [
        "sesion",
        "nombre_grupo",
        "item_num",
        "raw_plana",
        "con_contrato",
        "source_url",
        "extracted_at",
    ]

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay HTML en: {HTML_DIR.resolve()}")

    rows = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        source_url = guess_source_url(html)
        nombre_grupo = nombre_grupo_from_filename(f)

        table_html = find_table_by_exact_header(html, TABLE_TITLE)
        if not table_html:
            continue

        items = extract_items_raw(table_html)
        for it in items:
            rows.append(
                {
                    "sesion": SESION,
                    "nombre_grupo": nombre_grupo,
                    "item_num": it.get("item_num", ""),
                    "raw_plana": it.get("raw_plana", ""),
                    "con_contrato": it.get("con_contrato", ""),
                    "source_url": source_url,
                    "extracted_at": extracted_at,
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print(f"✅ Listo: {OUT_CSV} | rows={len(rows)}")


if __name__ == "__main__":
    build_csv()