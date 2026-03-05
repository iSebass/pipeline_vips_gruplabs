# dp_estrategias_comunicacion_conocimiento.py
# ------------------------------------------------------------
# DP - Divulgación Pública de la Ciencia
# Tabla objetivo (encabezado):
#   "Estrategias de Comunicación del Conocimiento"
#
# Extrae por ítem:
# - item_num
# - titulo
# - descripcion (si existe)
# - tipo_clasificado (FORO / MUESTRA / PONENCIA / ...)
# - regla_clasificacion (keyword/patrón que disparó)
# - confianza (ALTA/MEDIA/BAJA)
#
# Salida:
#   data/clean/dp/dp_estrategias_comunicacion_conocimiento.csv
# ------------------------------------------------------------

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ================== CONFIG ==================
SESION = "Divulgación Pública de la Ciencia"
SUBTIPO_DP = "ESTRATEGIAS_COMUNICACION_CONOCIMIENTO"
TABLE_HEADER = "Estrategias de Comunicación del Conocimiento"

HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/dp")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dp_estrategias_comunicacion_conocimientoV2.csv"


# ================== HTML UTILS ==================
_BR_RE = re.compile(r"(?i)<br\s*/?>")
_TAG_RE = re.compile(r"<[^>]+>")


def clean_text_preserve_breaks(html: str) -> str:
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


def extract_title(cell_html: str, raw_txt: str) -> str:
    # 1) primer <strong>...</strong>
    m = re.search(r"<strong>(.*?)</strong>", cell_html, flags=re.I | re.S)
    if m:
        t = clean_text_preserve_breaks(m.group(1))
        t = re.sub(r"\s+", " ", t).strip()
        return t

    # 2) fallback: primera línea sin numeración
    first = raw_txt.split("\n", 1)[0]
    first = re.sub(r"^\s*\d+\s*[\.\-]\s*", "", first).strip()
    return first


def pick_field(raw: str, patterns: list[str]) -> str:
    for pat in patterns:
        m = re.search(pat, raw, flags=re.I | re.S)
        if m:
            val = (m.group(1) or "").strip()
            val = re.sub(r"\s+", " ", val)
            return val
    return ""


# ================== CLASIFICADOR ==================
# Nota: priorizamos "ALTA" cuando es una palabra inequívoca.
# "MEDIA" cuando es razonable pero puede solaparse (p.ej. "charla" vs "conferencia").
# "BAJA" cuando no hay señales claras.

def classify_tipo(text: str) -> tuple[str, str, str]:
    """
    Retorna: (tipo_clasificado, regla_clasificacion, confianza)
    """
    t = norm(text)

    # --- Reglas ALTA (muy específicas) ---
    high_rules = [
        ("PONENCIA", r"\bponencia\b|\bponencias\b", "keyword:ponencia"),
        ("FORO", r"\bforo\b|\bforos\b", "keyword:foro"),
        ("MUESTRA", r"\bmuestra\b|\bmuestras\b|\bexhibici[oó]n\b|\bexposici[oó]n\b", "keyword:muestra/exhibicion"),
        ("FERIA", r"\bferia\b|\bferias\b", "keyword:feria"),
        ("CONGRESO", r"\bcongreso\b|\bcongresos\b", "keyword:congreso"),
        ("SIMPOSIO", r"\bsimposio\b|\bsimposios\b", "keyword:simposio"),
        ("SEMINARIO", r"\bseminario\b|\bseminarios\b", "keyword:seminario"),
        ("WEBINAR", r"\bwebinar\b|\bwebinario\b|\ben\s*l[ií]nea\b", "keyword:webinar/en linea"),
        ("CONVERSATORIO", r"\bconversatorio\b|\bconversatorios\b", "keyword:conversatorio"),
        ("PANEL", r"\bpanel\b|\bpaneles\b", "keyword:panel"),
        ("CATEDRA", r"\bc[aá]tedra\b", "keyword:catedra"),
        ("CAPACITACION", r"\bcapacitaci[oó]n\b|\bcapacitaciones\b", "keyword:capacitacion"),
        ("TALLER", r"\btaller\b|\btalleres\b", "keyword:taller"),
        ("CURSO", r"\bcurso\b|\bcursos\b", "keyword:curso"),
        ("CHARLA", r"\bcharla\b|\bcharlas\b", "keyword:charla"),
        ("CONFERENCIA", r"\bconferencia\b|\bconferencias\b", "keyword:conferencia"),
        ("ENTREVISTA", r"\bentrevista\b|\bentrevistas\b", "keyword:entrevista"),
        ("RADIO", r"\bradio\b|\bemisora\b|\bprograma radial\b", "keyword:radio"),
        ("TV", r"\btelevisi[oó]n\b|\bcanal\b|\bprograma de tv\b", "keyword:tv"),
        ("PODCAST", r"\bpodcast\b|\bspotify\b|\bepisodio\b", "keyword:podcast"),
        ("ARTICULO_DIVULGACION", r"\bart[ií]culo\b.*\bdivulgaci[oó]n\b|\bnota\b.*\bdivulgaci[oó]n\b", "keyword:articulo divulgacion"),
        ("BOLETIN", r"\bbolet[ií]n\b|\bnewsletter\b", "keyword:boletin"),
    ]

    for tipo, pat, rule in high_rules:
        if re.search(pat, t, flags=re.I):
            return tipo, rule, "ALTA"

    # --- Reglas MEDIA (más ambiguas) ---
    medium_rules = [
        ("SOCIALIZACION", r"\bsocializaci[oó]n\b|\bpresentaci[oó]n de resultados\b", "keyword:socializacion/resultados"),
        ("JORNADA", r"\bjornada\b|\bjornadas\b", "keyword:jornada"),
        ("ENCUENTRO", r"\bencuentro\b|\bencuentros\b", "keyword:encuentro"),
        ("EVENTO", r"\bevento\b|\beventos\b", "keyword:evento"),
        ("CAMPAÑA", r"\bcampa[nñ]a\b|\bcampana\b", "keyword:campana"),
        ("DIFUSION_DIGITAL", r"\bredes sociales\b|\bfacebook\b|\binstagram\b|\byoutube\b|\btiktok\b", "keyword:redes"),
    ]

    for tipo, pat, rule in medium_rules:
        if re.search(pat, t, flags=re.I):
            return tipo, rule, "MEDIA"

    # --- Sin señales ---
    return "NO_CLASIFICADO", "none", "BAJA"


# ================== PARSER DE ITEMS ==================
def extract_items_from_table(table_html: str) -> list[dict]:
    """
    Extrae cada <tr> no encabezado. El item suele venir en el segundo <td>.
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

        # Intentar capturar "Descripción:" si existe
        descripcion = pick_field(
            raw_txt,
            [
                r"Descripci[oó]n\s*:\s*(.*)",
                r"Resumen\s*:\s*(.*)",
                r"Objetivo\s*:\s*(.*)",
            ],
        )

        # Clasificar usando (título + descripción + raw completo)
        blob = " ".join([titulo, descripcion, raw_txt]).strip()
        tipo_clasificado, regla, confianza = classify_tipo(blob)

        rows.append(
            {
                "item_num": item_num,
                "titulo": titulo,
                "descripcion": descripcion,
                "tipo_clasificado": tipo_clasificado,
                "regla_clasificacion": regla,
                "confianza": confianza,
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
        "descripcion",
        "tipo_clasificado",
        "regla_clasificacion",
        "confianza",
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
                    "descripcion": it.get("descripcion", ""),
                    "tipo_clasificado": it.get("tipo_clasificado", ""),
                    "regla_clasificacion": it.get("regla_clasificacion", ""),
                    "confianza": it.get("confianza", ""),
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