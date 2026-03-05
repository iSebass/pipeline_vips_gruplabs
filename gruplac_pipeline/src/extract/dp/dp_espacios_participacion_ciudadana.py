# dp_espacios_participacion_ciudadana.py
# ------------------------------------------------------------
# DP - Divulgación Pública de la Ciencia
# Tabla objetivo (encabezado):
#   "Espacios de Participación Ciudadana"
#
# Estrategia:
# - Leer HTMLs locales (descargados con Postman) desde data/raw/grupos_detalle
# - Encontrar la tabla por encabezado (celdaEncabezado colspan=2)
# - Extraer cada item (1.-, 2.-, ...)
# - Normalizar campos clave para dashboard
#
# Salida:
#   data/clean/dp/dp_espacios_participacion_ciudadana.csv
# ------------------------------------------------------------

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ================== CONFIG ==================
SESION = "Divulgación Pública de la Ciencia"
SUBTIPO_DP = "ESPACIOS_PARTICIPACION_CIUDADANA"
TABLE_HEADER = "Espacios de Participación Ciudadana"

HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/dp")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dp_espacios_participacion_ciudadana.csv"


# ================== UTILS ==================
_BR_RE = re.compile(r"(?i)<br\s*/?>")
_TAG_RE = re.compile(r"<[^>]+>")


def clean_text_preserve_breaks(html: str) -> str:
    """Convierte <br> a saltos de línea y elimina tags conservando líneas."""
    if html is None:
        return ""
    s = unescape(str(html))
    s = _BR_RE.sub("\n", s)
    s = _TAG_RE.sub(" ", s)
    s = s.replace("\xa0", " ")
    lines = []
    for ln in s.split("\n"):
        ln = re.sub(r"\s+", " ", ln).strip()
        if ln:
            lines.append(ln)
    return "\n".join(lines)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def nombre_grupo_from_filename(p: Path) -> str:
    """Tu convención actual: nombre del grupo desde filename."""
    return re.sub(r"\s+", " ", p.stem.replace("_", " ")).strip()


def guess_source_url(html: str) -> str:
    m = re.search(r"visualiza/visualizagr\.jsp\?nro=(\d+)", html, flags=re.I)
    if m:
        return f"https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={m.group(1)}"
    return ""


def find_table_by_header(html: str, header_text: str) -> str | None:
    """
    Encuentra la <table> cuyo primer <td class="celdaEncabezado" colspan="2">
    coincide con header_text.
    OJO: en HTML viene con entidades (Participaci&oacute;n), por eso se usa unescape().
    """
    tables = re.findall(r"(<table\b[^>]*>.*?</table>)", html, flags=re.I | re.S)
    target = norm(header_text)

    for tb in tables:
        m = re.search(
            r"<td[^>]*class=['\"]celdaEncabezado['\"][^>]*colspan=['\"]2['\"][^>]*>(.*?)</td>",
            tb,
            flags=re.I | re.S,
        )
        if not m:
            continue

        hdr = clean_text_preserve_breaks(m.group(1))
        if norm(hdr) == target:
            return tb

    return None


def extract_items_from_table(table_html: str) -> list[dict]:
    """
    Parseo específico observado en tus HTML:
      1.- <strong>TITULO</strong> en CIUDAD
      desde YYYY-MM-DD - hasta YYYY-MM-DD
      Número de participantes: N, Página web: URL
    """
    rows: list[dict] = []

    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        # Saltar encabezados
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        raw_txt = clean_text_preserve_breaks(tds[1])
        if not raw_txt:
            continue

        # Debe iniciar con "n.-"
        first_line = raw_txt.split("\n", 1)[0]
        mnum = re.match(r"^\s*(\d+)\s*[\.\-]", first_line)
        if not mnum:
            continue

        item_num = mnum.group(1)

        # TITULO: dentro de strong (si existe)
        mtitle = re.search(r"<strong>(.*?)</strong>", tds[1], flags=re.I | re.S)
        titulo = clean_text_preserve_breaks(mtitle.group(1)) if mtitle else ""
        titulo = re.sub(r"\s+", " ", titulo).strip()

        # CIUDAD: después de " en "
        ciudad = ""
        mcity = re.search(r"</strong>\s*en\s*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ\s\-\.\']+)", tds[1], flags=re.I)
        if mcity:
            ciudad = re.sub(r"\s+", " ", unescape(mcity.group(1))).strip()
            ciudad = re.sub(r"<[^>]+>", " ", ciudad).strip()

        # Fechas: desde yyyy-mm-dd - hasta yyyy-mm-dd
        fecha_inicio = ""
        fecha_fin = ""
        mdates = re.search(
            r"desde\s+(\d{4}-\d{2}-\d{2})\s*-\s*hasta\s+(\d{4}-\d{2}-\d{2})",
            raw_txt,
            flags=re.I,
        )
        if mdates:
            fecha_inicio = mdates.group(1)
            fecha_fin = mdates.group(2)

        # Participantes
        num_participantes = ""
        mp = re.search(r"N[uú]mero de participantes:\s*([0-9]+)", raw_txt, flags=re.I)
        if mp:
            num_participantes = mp.group(1)

        # Página web
        pagina_web = ""
        mw = re.search(r"P[aá]gina web:\s*(.*)$", raw_txt, flags=re.I | re.M)
        if mw:
            pagina_web = mw.group(1).strip()

        rows.append(
            {
                "item_num": item_num,
                "titulo": titulo,
                "ciudad": ciudad,
                "fecha_inicio": fecha_inicio,
                "fecha_fin": fecha_fin,
                "num_participantes": num_participantes,
                "pagina_web": pagina_web,
                "raw_item_text": raw_txt,
            }
        )

    return rows


# ================== PIPELINE ==================
def build_csv() -> Path:
    extracted_at = datetime.now(timezone.utc).isoformat()

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe la carpeta: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay archivos .html en: {HTML_DIR.resolve()}")

    fieldnames = [
        "sesion",
        "subtipo_dp",
        "nombre_grupo",
        "item_num",
        "titulo",
        "ciudad",
        "fecha_inicio",
        "fecha_fin",
        "num_participantes",
        "pagina_web",
        "source_url",
        "extracted_at",
        "raw_item_text",
    ]

    out_rows = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        nombre_grupo = nombre_grupo_from_filename(f)
        source_url = guess_source_url(html)

        table_html = find_table_by_header(html, TABLE_HEADER)
        if not table_html:
            continue

        items = extract_items_from_table(table_html)
        for it in items:
            out_rows.append(
                {
                    "sesion": SESION,
                    "subtipo_dp": SUBTIPO_DP,
                    "nombre_grupo": nombre_grupo,
                    "item_num": it.get("item_num", ""),
                    "titulo": it.get("titulo", ""),
                    "ciudad": it.get("ciudad", ""),
                    "fecha_inicio": it.get("fecha_inicio", ""),
                    "fecha_fin": it.get("fecha_fin", ""),
                    "num_participantes": it.get("num_participantes", ""),
                    "pagina_web": it.get("pagina_web", ""),
                    "source_url": source_url,
                    "extracted_at": extracted_at,
                    "raw_item_text": it.get("raw_item_text", ""),
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(out_rows)

    print(f"✅ OK: {OUT_CSV} | rows={len(out_rows)}")
    return OUT_CSV


if __name__ == "__main__":
    build_csv()