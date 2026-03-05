# dp_producciones_contenido_digital_recursos_graficos_raw.py
# ------------------------------------------------------------
# RAW legible (tipo Scienti/Minciencias) para tabla DP:
# "Producciones de contenido digital - Recursos gráficos"
#
# - Convierte <br> en saltos de línea
# - Limpia tags y conserva estructura en líneas
# - NO guarda HTML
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

OUT_CSV = OUT_DIR / "dp_producciones_contenido_digital_recursos_graficos_raw.csv"

SESION = "Divulgación pública de la ciencia"
SUBCATEGORIA = "Producciones de contenido digital - Recursos gráficos"
TARGET_TABLE_TITLE = "Producciones de contenido digital - Recursos gráficos"


# ========= HELPERS =========
def norm_text(s: str) -> str:
    s = unescape(s or "")
    s = re.sub(r"\s+", " ", s).strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s


TARGET_NORM = norm_text(TARGET_TABLE_TITLE)


def extract_group_name_from_filename(p: Path) -> str:
    name = p.stem
    name = re.sub(r"^\d+\s*", "", name)  # quitar "01"
    name = re.sub(r"^\d+", "", name)
    name = name.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name


def to_plain_scienti(html_fragment: str) -> str:
    """
    Convierte un fragmento HTML a texto legible tipo Scienti:
    - <br> y </p> -> \n
    - elimina tags
    - colapsa espacios pero conserva saltos de línea
    """
    s = unescape(html_fragment or "")

    # normalizar saltos
    s = re.sub(r"<\s*br\s*/?\s*>", "\n", s, flags=re.I)
    s = re.sub(r"</\s*p\s*>", "\n", s, flags=re.I)

    # remover scripts/styles (por si aparecen)
    s = re.sub(r"<script[\s\S]*?</script>", " ", s, flags=re.I)
    s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.I)

    # quitar tags restantes
    s = re.sub(r"<[^>]+>", " ", s)

    # limpiar por línea
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in s.splitlines()]
    lines = [ln for ln in lines if ln]

    return "\n".join(lines).strip()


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
        hdr_text = to_plain_scienti(hdr.group(1))
        if norm_text(hdr_text) == TARGET_NORM:
            return tb
    return None


def extract_item_blocks(table_html: str) -> list[str]:
    """
    Estructura desconocida:
    - ignora TRs con celdaEncabezado
    - toma TD de contenido (2do TD si existe, si no el único)
    - devuelve texto scienti-like por item
    """
    items: list[str] = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)

    for tr in trs:
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if not tds:
            continue

        content_td = tds[1] if len(tds) >= 2 else tds[0]
        txt = to_plain_scienti(content_td)
        if txt:
            items.append(txt)

    return items


# ========= MAIN =========
def build_csv() -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fieldnames = [
        "sesion",
        "subcategoria",
        "nombre_grupo",
        "item_index",
        "raw_text_item",
    ]

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe HTML_DIR: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay .html en: {HTML_DIR.resolve()}")

    rows: list[dict] = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        nombre_grupo = extract_group_name_from_filename(f)

        table_html = find_target_table(html)
        if not table_html:
            continue

        items = extract_item_blocks(table_html)
        for idx, txt in enumerate(items, start=1):
            rows.append(
                {
                    "sesion": SESION,
                    "subcategoria": SUBCATEGORIA,
                    "nombre_grupo": nombre_grupo,
                    "item_index": idx,
                    "raw_text_item": txt,
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print(f"✅ OK -> {OUT_CSV} | rows={len(rows)} | extracted_at={extracted_at}")


if __name__ == "__main__":
    build_csv()