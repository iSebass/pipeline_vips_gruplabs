# dp_estrategias_comunicacion_conocimiento.py
# ------------------------------------------------------------
# DP - Divulgación Pública de la Ciencia
# Tabla objetivo:
#   "Estrategias de Comunicación del Conocimiento"
#
# Objetivo:
# - Recorrer TODOS los HTML de grupos (16) en data/raw/grupos_detalle
# - Extraer items de la tabla y clasificar cada item por formato:
#   foro, muestra, ponencia, seminario, congreso, simposio, webinar,
#   taller, curso/capacitación, socialización, charla/conferencia,
#   encuentro, panel/mesa, entrevista, campaña, publicación, otro.
#
# Salida: 1 CSV (detalle)
# ------------------------------------------------------------

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ---------------- CONFIG ----------------
SESION = "Divulgación Pública de la Ciencia"
SUBTIPO_DP = "ESTRATEGIAS_COMUNICACION"
TABLE_TITLE = "Estrategias de Comunicación del Conocimiento"

HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/dp")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dp_estrategias_comunicacion_conocimiento.csv"


# -------------- HELPERS ----------------
_BR_RE = re.compile(r"(?i)<br\s*/?>")
_TAG_RE = re.compile(r"<[^>]+>")


def clean_text_preserve_breaks(html: str) -> str:
    """Convierte <br> a saltos de línea y limpia tags sin destruir líneas."""
    if html is None:
        return ""
    s = unescape(str(html))
    s = _BR_RE.sub("\n", s)
    s = _TAG_RE.sub(" ", s)

    lines = []
    for ln in s.split("\n"):
        ln = re.sub(r"\s+", " ", ln).strip()
        if ln:
            lines.append(ln)
    return "\n".join(lines)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def nombre_grupo_from_filename(p: Path) -> str:
    name = p.stem.replace("_", " ").strip()
    return re.sub(r"\s+", " ", name)


def guess_source_url(html: str) -> str:
    m = re.search(r"visualiza/visualizagr\.jsp\?nro=(\d+)", html)
    if m:
        return f"https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={m.group(1)}"
    return ""


def find_table_by_exact_header(html: str, title: str) -> str | None:
    """Retorna el HTML de la tabla cuyo celdaEncabezado coincide exactamente con title."""
    tables = re.findall(r"(<table\b[^>]*>.*?</table>)", html, flags=re.I | re.S)
    target = norm(title)

    for tb in tables:
        hdr = re.search(
            r"<td[^>]*class=['\"]celdaEncabezado['\"][^>]*colspan=['\"]2['\"][^>]*>(.*?)</td>",
            tb,
            flags=re.I | re.S,
        )
        if not hdr:
            continue

        header_txt = clean_text_preserve_breaks(hdr.group(1))
        if norm(header_txt) == target:
            return tb
    return None


def _strip_item_prefix(line: str) -> str:
    return re.sub(r"^\s*\d+\s*[\.\-]\s*", "", (line or "")).strip()


def parse_spanish_month_year_to_ym(month: str, year: str) -> str:
    """Devuelve 'Mes-YYYY' conservando mes como aparece (sirve para dashboard)."""
    m = (month or "").strip()
    y = (year or "").strip()
    return f"{m}-{y}" if (m and y) else ""


def clasificar_formato(titulo: str, descripcion: str) -> tuple[str, str, str]:
    """
    Clasificación por keywords (tolerante, auditable).
    Retorna:
      - formato_principal (primera regla que matchea)
      - formatos_detectados (multi-etiqueta separada por ;)
      - texto_clasificacion (texto normalizado usado para clasificar)
    """
    base = f"{titulo or ''} {descripcion or ''}"
    txt = norm(base)

    # Orden = prioridad (si aparecen varias palabras, gana la primera regla)
    rules: list[tuple[str, str]] = [
        ("FORO", r"\bforo\b"),
        ("MUESTRA", r"\bmuestra\b|\bexpo\b|\bferia\b|exposici[oó]n"),
        ("PONENCIA", r"\bponencia\b|\bponencista\b"),
        ("SEMINARIO", r"\bseminario\b"),
        ("CONGRESO", r"\bcongreso\b"),
        ("SIMPOSIO", r"\bsimposio\b"),
        ("WEBINAR", r"\bwebinar\b|\bwebinario\b"),
        ("TALLER", r"\btaller\b"),
        ("CURSO/CAPACITACIÓN", r"\bcurso\b|capacitaci[oó]n|formaci[oó]n"),
        ("SOCIALIZACIÓN", r"\bsocializaci[oó]n\b|socializar"),
        ("CHARLA/CONFERENCIA", r"\bcharla\b|\bconferencia\b"),
        ("ENCUENTRO", r"\bencuentro\b"),
        ("MESA/PANEL", r"\bpanel\b|\bmesa\b|\bconversatorio\b"),
        ("ENTREVISTA", r"\bentrevista\b"),
        ("CAMPAÑA", r"\bcampa[nñ]a\b"),
        ("PUBLICACIÓN", r"\bbolet[ií]n\b|\brevista\b|\bnota\b|\bart[ií]culo\b|\bpublicaci[oó]n\b"),
    ]

    encontrados = [name for name, rx in rules if re.search(rx, txt)]
    formato_principal = encontrados[0] if encontrados else "OTRO"
    return formato_principal, ";".join(encontrados), txt


def parse_item(raw_text: str) -> dict:
    """
    Parsing tolerante. En esta tabla usualmente viene:
      "1.- <algo> : desde <Mes> <YYYY> hasta <Mes> <YYYY>"
      "Descripción: ..."
    pero puede variar.
    """
    lines = [ln.strip() for ln in raw_text.split("\n") if ln.strip()]
    joined = " ".join(lines)

    item_num = ""
    titulo = ""
    fecha_inicio = ""
    fecha_fin = ""
    descripcion = ""

    if lines:
        mnum = re.match(r"^\s*(\d+)\s*[\.\-]", lines[0])
        if mnum:
            item_num = mnum.group(1)

        first = lines[0]
        first_clean = _strip_item_prefix(first)

        # Caso A: "TITULO : ..."
        m_title = re.match(r"^(.*?)\s*:\s*(.*)$", first_clean)
        if m_title:
            titulo = m_title.group(1).strip()
        else:
            titulo = first_clean.strip()

    # Fechas: "desde Mes YYYY hasta Mes YYYY"
    mdates = re.search(
        r"desde\s+([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)\s+(\d{4})\s+hasta\s+([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)\s+(\d{4})",
        joined,
        flags=re.I,
    )
    if mdates:
        fecha_inicio = parse_spanish_month_year_to_ym(mdates.group(1), mdates.group(2))
        fecha_fin = parse_spanish_month_year_to_ym(mdates.group(3), mdates.group(4))

    # Descripción (multilínea)
    mdesc = re.search(r"Descripci[oó]n:\s*(.*)$", raw_text, flags=re.I | re.S)
    if mdesc:
        descripcion = re.sub(r"\s+", " ", mdesc.group(1)).strip()

    formato_principal, formatos_detectados, texto_clasificacion = clasificar_formato(titulo, descripcion)

    return {
        "item_num": item_num,
        "titulo": titulo,
        "fecha_inicio": fecha_inicio,
        "fecha_fin": fecha_fin,
        "descripcion": descripcion,
        "formato_principal": formato_principal,
        "formatos_detectados": formatos_detectados,
        "texto_clasificacion": texto_clasificacion,
        "raw_item_text": raw_text,
    }


def extract_items_from_table(table_html: str) -> list[dict]:
    items: list[dict] = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)

    for tr in trs:
        # Saltar encabezados
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        raw = clean_text_preserve_breaks(tds[1])
        if not raw:
            continue

        first = raw.split("\n", 1)[0]
        if not re.match(r"^\s*\d+\s*[\.\-]", first):
            continue

        items.append(parse_item(raw))

    return items


# ---------------- MAIN ----------------
def build_csv() -> Path:
    extracted_at = datetime.now(timezone.utc).isoformat()

    fieldnames = [
        "sesion",
        "subtipo_dp",
        "nombre_grupo",
        "item_num",
        "formato_principal",
        "formatos_detectados",
        "titulo",
        "fecha_inicio",
        "fecha_fin",
        "descripcion",
        "texto_clasificacion",
        "source_url",
        "extracted_at",
        "raw_item_text",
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

        items = extract_items_from_table(table_html)
        for it in items:
            rows.append(
                {
                    "sesion": SESION,
                    "subtipo_dp": SUBTIPO_DP,
                    "nombre_grupo": nombre_grupo,
                    "item_num": it.get("item_num", ""),
                    "formato_principal": it.get("formato_principal", ""),
                    "formatos_detectados": it.get("formatos_detectados", ""),
                    "titulo": it.get("titulo", ""),
                    "fecha_inicio": it.get("fecha_inicio", ""),
                    "fecha_fin": it.get("fecha_fin", ""),
                    "descripcion": it.get("descripcion", ""),
                    "texto_clasificacion": it.get("texto_clasificacion", ""),
                    "source_url": source_url,
                    "extracted_at": extracted_at,
                    "raw_item_text": it.get("raw_item_text", ""),
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print(f"✅ Listo: {OUT_CSV} | rows={len(rows)}")
    return OUT_CSV


if __name__ == "__main__":
    build_csv()