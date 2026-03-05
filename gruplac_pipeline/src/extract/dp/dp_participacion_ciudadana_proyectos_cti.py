# dp_participacion_ciudadana_proyectos_cti.py
# ------------------------------------------------------------
# DP - Divulgación Pública de la Ciencia
# Tabla objetivo (encabezado):
#   "Participación Ciudadana en Proyectos de CTI"
#
# Extrae por ítem:
# - item_num
# - titulo
# - mes_inicio, anio_inicio
# - mes_fin, anio_fin
# - fecha_inicio_ym (YYYY-MM)
# - fecha_fin_ym (YYYY-MM)
# - descripcion
#
# Salida:
#   data/clean/dp/dp_participacion_ciudadana_proyectos_cti.csv
# ------------------------------------------------------------

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ================== CONFIG ==================
SESION = "Divulgación Pública de la Ciencia"
SUBTIPO_DP = "PARTICIPACION_CIUDADANA_PROYECTOS_CTI"
TABLE_HEADER = "Participación Ciudadana en Proyectos de CTI"

HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/dp")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dp_participacion_ciudadana_proyectos_cti.csv"


# ================== UTILS ==================
_BR_RE = re.compile(r"(?i)<br\s*/?>")
_TAG_RE = re.compile(r"<[^>]+>")

MONTHS_ES = {
    "enero": "01",
    "febrero": "02",
    "marzo": "03",
    "abril": "04",
    "mayo": "05",
    "junio": "06",
    "julio": "07",
    "agosto": "08",
    "septiembre": "09",
    "setiembre": "09",
    "octubre": "10",
    "noviembre": "11",
    "diciembre": "12",
}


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


def parse_mes_anio(txt: str) -> tuple[str, str]:
    """
    Entrada: 'Enero 2020' (o con espacios raros)
    Salida: ('enero', '2020') normalizados. Si falla, ('','')
    """
    s = re.sub(r"\s+", " ", (txt or "")).strip()
    m = re.search(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)\s+(\d{4})", s)
    if not m:
        return "", ""
    mes = norm(m.group(1))
    anio = m.group(2)
    return mes, anio


def ym_from_mes_anio(mes: str, anio: str) -> str:
    mm = MONTHS_ES.get(norm(mes), "")
    if not (mm and anio):
        return ""
    return f"{anio}-{mm}"


def extract_items_from_table(table_html: str) -> list[dict]:
    """
    Ítem observado:
      1.- <strong>TITULO</strong>: desde Enero 2020 hasta Noviembre 2020 <br>
      Descripción: ...
    """
    rows: list[dict] = []

    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        cell_html = tds[1]
        raw_txt = clean_text_preserve_breaks(cell_html)
        if not raw_txt:
            continue

        # Debe iniciar con "n.-"
        first_line = raw_txt.split("\n", 1)[0]
        mnum = re.match(r"^\s*(\d+)\s*[\.\-]", first_line)
        if not mnum:
            continue
        item_num = mnum.group(1)

        # Título dentro de <strong>...</strong>
        mtitle = re.search(r"<strong>(.*?)</strong>", cell_html, flags=re.I | re.S)
        titulo = clean_text_preserve_breaks(mtitle.group(1)) if mtitle else ""
        titulo = re.sub(r"\s+", " ", titulo).strip()

        # Rango temporal: "desde Mes Año hasta Mes Año"
        mes_inicio = anio_inicio = mes_fin = anio_fin = ""
        mrange = re.search(
            r"desde\s+([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+\s+\d{4})\s+hasta\s+([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+\s+\d{4})",
            raw_txt,
            flags=re.I,
        )
        if mrange:
            mes_inicio, anio_inicio = parse_mes_anio(mrange.group(1))
            mes_fin, anio_fin = parse_mes_anio(mrange.group(2))

        fecha_inicio_ym = ym_from_mes_anio(mes_inicio, anio_inicio)
        fecha_fin_ym = ym_from_mes_anio(mes_fin, anio_fin)

        # Descripción (puede estar en la misma línea o siguientes)
        descripcion = ""
        mdesc = re.search(r"Descripci[oó]n:\s*(.*)", raw_txt, flags=re.I | re.S)
        if mdesc:
            descripcion = mdesc.group(1).strip()
            descripcion = re.sub(r"\s+", " ", descripcion)

        rows.append(
            {
                "item_num": item_num,
                "titulo": titulo,
                "mes_inicio": mes_inicio,
                "anio_inicio": anio_inicio,
                "mes_fin": mes_fin,
                "anio_fin": anio_fin,
                "fecha_inicio_ym": fecha_inicio_ym,
                "fecha_fin_ym": fecha_fin_ym,
                "descripcion": descripcion,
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
        "mes_inicio",
        "anio_inicio",
        "mes_fin",
        "anio_fin",
        "fecha_inicio_ym",
        "fecha_fin_ym",
        "descripcion",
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
                    "mes_inicio": it.get("mes_inicio", ""),
                    "anio_inicio": it.get("anio_inicio", ""),
                    "mes_fin": it.get("mes_fin", ""),
                    "anio_fin": it.get("anio_fin", ""),
                    "fecha_inicio_ym": it.get("fecha_inicio_ym", ""),
                    "fecha_fin_ym": it.get("fecha_fin_ym", ""),
                    "descripcion": it.get("descripcion", ""),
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