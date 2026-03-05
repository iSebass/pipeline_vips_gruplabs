# dp_estrategias_pedagogicas_fomento_cti.py
# ------------------------------------------------------------
# DP - Divulgación Pública de la Ciencia
# Tabla objetivo (encabezado):
#   "Estrategias Pedagógicas para el fomento a la CTI"
#
# Estrategia:
# - Leer HTMLs locales (Postman) desde data/raw/grupos_detalle
# - Encontrar tabla por encabezado celdaEncabezado colspan=2
# - Extraer items (1.-, 2.-, ...)
# - Parsear campos clave si existen (regex tolerantes)
#
# Salida:
#   data/clean/dp/dp_estrategias_pedagogicas_fomento_cti.csv
# ------------------------------------------------------------

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ================== CONFIG ==================
SESION = "Divulgación Pública de la Ciencia"
SUBTIPO_DP = "ESTRATEGIAS_PEDAGOGICAS_CTI"
TABLE_HEADER = "Estrategias Pedagógicas para el fomento a la CTI"

HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/dp")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dp_estrategias_pedagogicas_fomento_cti.csv"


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


def pick_field(raw: str, patterns: list[str]) -> str:
    """
    Busca el primer match para una lista de patrones tipo:
      r"Institución\s*:\s*(.*)"
    Devuelve el grupo 1 limpiado.
    """
    for pat in patterns:
        m = re.search(pat, raw, flags=re.I)
        if m:
            val = (m.group(1) or "").strip()
            val = re.sub(r"\s+", " ", val)
            return val
    return ""


def extract_title(cell_html: str, raw_txt: str) -> str:
    """
    Intenta:
    1) <strong>...</strong> (primer strong)
    2) Primera línea sin el "n.-"
    """
    m = re.search(r"<strong>(.*?)</strong>", cell_html, flags=re.I | re.S)
    if m:
        t = clean_text_preserve_breaks(m.group(1))
        return re.sub(r"\s+", " ", t).strip()

    first = raw_txt.split("\n", 1)[0]
    first = re.sub(r"^\s*\d+\s*[\.\-]\s*", "", first).strip()
    return first


def extract_items_from_table(table_html: str) -> list[dict]:
    """
    Parser robusto para ítems variados.

    Saca:
    - item_num
    - titulo
    - tipo_estrategia (si aparece)
    - publico_objetivo (si aparece)
    - institucion (si aparece)
    - ciudad (si aparece)
    - fecha (si aparece: YYYY-MM-DD o Mes-Año o 'Año: 2024, Mes: 4', etc.)
    - descripcion (si aparece)
    - pagina_web (si aparece)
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

        first_line = raw_txt.split("\n", 1)[0]
        mnum = re.match(r"^\s*(\d+)\s*[\.\-]", first_line)
        if not mnum:
            continue
        item_num = mnum.group(1)

        titulo = extract_title(cell_html, raw_txt)

        # Campos típicos (tolerantes a variación de redacción)
        tipo_estrategia = pick_field(
            raw_txt,
            [
                r"Tipo\s*(?:de\s*estrategia)?\s*:\s*(.*)",
                r"Tipo\s*:\s*(.*)",
                r"Estrategia\s*:\s*(.*)",  # en algunos casos se usa así
            ],
        )

        publico_objetivo = pick_field(
            raw_txt,
            [
                r"P[úu]blico\s*objetivo\s*:\s*(.*)",
                r"Poblaci[oó]n\s*(?:objetivo)?\s*:\s*(.*)",
                r"Beneficiarios\s*:\s*(.*)",
            ],
        )

        institucion = pick_field(
            raw_txt,
            [
                r"Instituci[oó]n\s*(?:solicitante|responsable|participante)?\s*:\s*(.*)",
                r"Instituci[oó]n\s*:\s*(.*)",
                r"Entidad\s*:\s*(.*)",
            ],
        )

        ciudad = pick_field(
            raw_txt,
            [
                r"Ciudad\s*:\s*(.*)",
                r"Municipio\s*:\s*(.*)",
                r"Lugar\s*:\s*(.*)",
            ],
        )

        # Fecha: intentar varias formas
        fecha = pick_field(
            raw_txt,
            [
                r"Fecha\s*(?:de\s*env[ií]o|de\s*realizaci[oó]n|inicio|fin)?\s*:\s*(\d{4}-\d{2}-\d{2})",
                r"Fecha\s*:\s*(\d{4}-\d{2}-\d{2})",
                r"Fecha\s*(?:de\s*env[ií]o)?\s*:\s*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+-\d{4})",
            ],
        )

        anio = pick_field(
            raw_txt,
            [
                r"A[nñ]o\s*(?:de\s*solicitud|de\s*realizaci[oó]n|de\s*registro)?\s*:\s*(\d{4})",
                r"A[nñ]o\s*:\s*(\d{4})",
            ],
        )

        mes = pick_field(
            raw_txt,
            [
                r"Mes\s*(?:de\s*solicitud|de\s*realizaci[oó]n|de\s*registro)?\s*:\s*(\d{1,2})",
                r"Mes\s*:\s*(\d{1,2})",
            ],
        )

        descripcion = pick_field(
            raw_txt,
            [
                r"Descripci[oó]n\s*:\s*(.*)",
                r"Resumen\s*:\s*(.*)",
                r"Objetivo\s*:\s*(.*)",
            ],
        )

        pagina_web = pick_field(
            raw_txt,
            [
                r"P[aá]gina\s*web\s*:\s*(.*)",
                r"URL\s*:\s*(.*)",
                r"Enlace\s*:\s*(.*)",
            ],
        )

        rows.append(
            {
                "item_num": item_num,
                "titulo": titulo,
                "tipo_estrategia": tipo_estrategia,
                "publico_objetivo": publico_objetivo,
                "institucion": institucion,
                "ciudad": ciudad,
                "fecha": fecha,
                "anio": anio,
                "mes": mes,
                "descripcion": descripcion,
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
        "tipo_estrategia",
        "publico_objetivo",
        "institucion",
        "ciudad",
        "fecha",
        "anio",
        "mes",
        "descripcion",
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
                    "tipo_estrategia": it.get("tipo_estrategia", ""),
                    "publico_objetivo": it.get("publico_objetivo", ""),
                    "institucion": it.get("institucion", ""),
                    "ciudad": it.get("ciudad", ""),
                    "fecha": it.get("fecha", ""),
                    "anio": it.get("anio", ""),
                    "mes": it.get("mes", ""),
                    "descripcion": it.get("descripcion", ""),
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