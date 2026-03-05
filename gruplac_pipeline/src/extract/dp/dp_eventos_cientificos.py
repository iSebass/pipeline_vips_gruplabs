# dp_eventos_cientificos.py
# ---------------------------------------------------------------------------
# DP (Divulgación Pública de la Ciencia) - Eventos Científicos
# Lee los 16 HTML locales y extrae:
# sesion, subcategoria, nombre de grupo, titulo, tipo de actividad, ambito, año, ciudad, tipo de participacion
# ---------------------------------------------------------------------------

from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from html import unescape
from pathlib import Path
from typing import List, Optional, Tuple


# ============== CONFIG ==============
HTML_DIR = Path("data/raw/grupos_detalle")          # ajusta si aplica
OUT_CSV = Path("data/clean/dp_eventos_cientificos.csv")

SESION = "Divulgación pública de la ciencia"
SUBCATEGORIA = "Eventos científicos"
TABLA_OBJETIVO = "Eventos Científicos"


# ============== UTILS ==============
def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def norm_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def strip_accents(s: str) -> str:
    if not s:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def group_name_from_filename(path: Path) -> str:
    # quita prefijo 01..16 y convierte underscores a espacios
    stem = path.stem
    stem = re.sub(r"^\d{2}", "", stem)
    stem = stem.lstrip("_- ")
    stem = stem.replace("_", " ")
    return norm_spaces(stem)


def find_table_html(full_html: str, header_text: str) -> Optional[str]:
    """
    Ubica el <table> que contiene el encabezado:
      <td class="celdaEncabezado"...>Eventos Científicos</td>
    y retorna el bloque completo de la tabla.
    """
    header_re = re.compile(
        r'<td[^>]*class="celdaEncabezado"[^>]*>\s*' +
        re.escape(header_text).replace(" ", r"\s*") +
        r"\s*</td>",
        flags=re.IGNORECASE,
    )
    m = header_re.search(full_html)
    if not m:
        # fallback más tolerante por si viene sin acentos o con variaciones menores
        h_plain = strip_accents(header_text).lower()
        haystack = strip_accents(unescape(full_html)).lower()
        if h_plain not in haystack:
            return None
        m2 = re.search(r'<td[^>]*class="celdaEncabezado"[^>]*>\s*Eventos\s*Cient', full_html, flags=re.IGNORECASE)
        if not m2:
            return None
        m = m2

    start = full_html.rfind("<table", 0, m.start())
    if start == -1:
        return None
    end = full_html.find("</table>", m.end())
    if end == -1:
        return None
    return full_html[start:end + len("</table>")]


def extract_item_tds(table_html: str) -> List[str]:
    """
    Extrae el HTML interno del TD de contenido (celdas0/celdas1)
    """
    td_re = re.compile(
        r'<td[^>]+class="celdas[01]"[^>]*>\s*(.*?)\s*</td>\s*</tr>',
        flags=re.IGNORECASE | re.DOTALL,
    )
    return td_re.findall(table_html)


def infer_ambito(ambito_raw: str, titulo: str) -> str:
    """
    Normaliza ambito a:
      Nacional | Internacional | ""
    Priorizando el valor explícito del HTML.
    Si no existe, infiere por título (conservador).
    """
    ar = norm_spaces(ambito_raw)
    ar_low = strip_accents(ar).lower()

    # normalizar basura
    if ar_low in {"null", "none", "n/a", "na", "-", "--"}:
        ar = ""
        ar_low = ""

    # 1) explícito
    if ar:
        if "intern" in ar_low:
            return "Internacional"
        if "nacion" in ar_low:
            return "Nacional"
        return ""  # si es raro, mejor vacío

    # 2) inferido por título (solo si no hay "Ámbito:")
    t_low = strip_accents(titulo).lower()
    if "intern" in t_low:
        return "Internacional"
    if "nacion" in t_low:
        return "Nacional"

    return ""


def extract_year_from_dates(fi: str, ff: str) -> str:
    """
    Año preferido: fecha_inicio; si no, fecha_fin.
    """
    if fi and re.match(r"^\d{4}-\d{2}-\d{2}$", fi):
        return fi[:4]
    if ff and re.match(r"^\d{4}-\d{2}-\d{2}$", ff):
        return ff[:4]
    return ""


def parse_item(item_html: str) -> dict:
    """
    Parsea un ítem de Eventos Científicos desde el HTML del TD.
    Busca:
      - tipo de actividad (en <strong>)
      - titulo (después de ":")
      - ciudad, fecha_inicio, fecha_fin (línea "Ciudad, desde YYYY-MM-DD - hasta YYYY-MM-DD")
      - ámbito (Ámbito: ...)
      - tipo de participacion (Tipos de participación: ...)
    """
    raw = item_html

    # tipo de actividad + titulo
    tt_m = re.search(
        r"<strong>\s*([^<]+?)\s*</strong>\s*:\s*(.*?)\s*<br",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    tipo_actividad = norm_spaces(unescape(tt_m.group(1))) if tt_m else ""
    titulo = norm_spaces(unescape(re.sub(r"<.*?>", " ", tt_m.group(2)))) if tt_m else ""

    # ciudad + fechas
    cf_m = re.search(
        r"<br>\s*(.*?),\s*desde\s*(\d{4}-\d{2}-\d{2})\s*-\s*hasta\s*(\d{4}-\d{2}-\d{2})",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    ciudad = norm_spaces(unescape(cf_m.group(1))) if cf_m else ""
    fecha_inicio = cf_m.group(2) if cf_m else ""
    fecha_fin = cf_m.group(3) if cf_m else ""

    # ámbito raw
    a_m = re.search(r"Ámbito:\s*([^,]+)", unescape(raw), flags=re.IGNORECASE)
    ambito_raw = norm_spaces(a_m.group(1)) if a_m else ""
    ambito = infer_ambito(ambito_raw, titulo)

    # tipo de participacion
    p_m = re.search(
        r"Tipos de participación:\s*(.*?)\s*<br",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    tipo_participacion = norm_spaces(unescape(re.sub(r"<.*?>", " ", p_m.group(1)))) if p_m else ""
    tipo_participacion = tipo_participacion.replace(" ,", ",").strip(" ,")

    anio = extract_year_from_dates(fecha_inicio, fecha_fin)

    return {
        "titulo": titulo,
        "tipo_actividad": tipo_actividad,
        "ambito": ambito,
        "anio": anio,
        "ciudad": ciudad,
        "tipo_participacion": tipo_participacion,
    }


# ============== PIPELINE ==============
@dataclass
class RunStats:
    files_total: int = 0
    files_with_table: int = 0
    items_total: int = 0


def extract_rows(html_dir: Path) -> Tuple[List[dict], RunStats]:
    rows: List[dict] = []
    stats = RunStats()

    html_files = sorted(html_dir.glob("*.html"))
    stats.files_total = len(html_files)

    for fp in html_files:
        group_name = group_name_from_filename(fp)

        html = fp.read_text(encoding="utf-8", errors="ignore")
        html = unescape(html)

        table_html = find_table_html(html, TABLA_OBJETIVO)
        if not table_html:
            continue

        stats.files_with_table += 1
        item_tds = extract_item_tds(table_html)

        for td_html in item_tds:
            parsed = parse_item(td_html)

            # ignorar filas totalmente vacías (tabla vacía o td raro)
            if not any([parsed["titulo"], parsed["tipo_actividad"], parsed["ambito"], parsed["anio"], parsed["ciudad"], parsed["tipo_participacion"]]):
                continue

            rows.append({
                "sesion": SESION,
                "subcategoria": SUBCATEGORIA,
                "nombre de grupo": group_name,
                "titulo": parsed["titulo"],
                "tipo de actividad": parsed["tipo_actividad"],
                "ambito": parsed["ambito"],
                "año": parsed["anio"],
                "ciudad": parsed["ciudad"],
                "tipo de participacion": parsed["tipo_participacion"],
            })
            stats.items_total += 1

    return rows, stats


def write_csv(rows: List[dict], out_csv: Path) -> None:
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    headers = [
        "sesion",
        "subcategoria",
        "nombre de grupo",
        "titulo",
        "tipo de actividad",
        "ambito",
        "año",
        "ciudad",
        "tipo de participacion",
    ]

    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=headers)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def build_csv(html_dir: Path = HTML_DIR, out_csv: Path = OUT_CSV) -> Path:
    rows, stats = extract_rows(html_dir)
    write_csv(rows, out_csv)

    print("[OK] DP - Eventos Científicos")
    print(f"     HTML_DIR         : {html_dir}")
    print(f"     OUT_CSV          : {out_csv}")
    print(f"     files_total      : {stats.files_total}")
    print(f"     files_with_table : {stats.files_with_table}")
    print(f"     items_total      : {stats.items_total}")
    print(f"     extracted_at     : {now_iso()}")
    return out_csv


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Extractor DP - Eventos Científicos")
    parser.add_argument("--html-dir", default=str(HTML_DIR), help="Carpeta con los HTML de grupos")
    parser.add_argument("--out", default=str(OUT_CSV), help="Ruta CSV de salida")
    args = parser.parse_args()

    build_csv(Path(args.html_dir), Path(args.out))