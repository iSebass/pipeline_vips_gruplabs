from __future__ import annotations

import csv
import hashlib
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# =========================
# CONFIG
# =========================
SESION = "Divulgación Pública de la Ciencia"

HTML_DIR = Path("data/raw/grupos_detalle")  # carpeta con tus 16 HTML
OUT_DIR = Path("data/clean/dp")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dp_divulgacion_publica_contenidos.csv"

DP_TABLES = [
    ("AUDIO", "Generaciónes de contenido de audio"),
    ("IMPRESO", "Generación de Contenido Impreso"),
    ("MULTIMEDIA", "Generación de Contenido Multimedia"),
    ("VIRTUAL", "Generación de Contenido Virtual"),
]


# =========================
# HELPERS
# =========================
_BR_RE = re.compile(r"(?i)<br\s*/?>")
_TAG_RE = re.compile(r"<[^>]+>")

def norm_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()

def norm_cmp(s: str) -> str:
    return norm_spaces(s).lower()

def clean_text_preserve_breaks(html: str) -> str:
    if html is None:
        return ""
    s = unescape(str(html))
    s = _BR_RE.sub("\n", s)
    s = _TAG_RE.sub(" ", s)
    lines = []
    for ln in s.split("\n"):
        ln = norm_spaces(ln)
        if ln:
            lines.append(ln)
    return "\n".join(lines)

def guess_source_url(html: str) -> str:
    m = re.search(r"visualiza/visualizagr\.jsp\?nro=(\d+)", html)
    if m:
        return f"https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={m.group(1)}"
    return ""

def nombre_grupo_from_filename(p: Path) -> str:
    name = p.stem
    name = re.sub(r"^\d+\s*", "", name)  # quita "01", "02", etc
    name = name.replace("_", " ")
    return norm_spaces(name)

def find_table_by_exact_header(html: str, title: str) -> str | None:
    tables = re.findall(r"(<table\b[^>]*>.*?</table>)", html, flags=re.I | re.S)
    target = norm_cmp(title)

    for tb in tables:
        hdr = re.search(
            r"<td[^>]*class=['\"]celdaEncabezado['\"][^>]*colspan=['\"]2['\"][^>]*>(.*?)</td>",
            tb,
            flags=re.I | re.S,
        )
        if not hdr:
            continue
        header_txt = clean_text_preserve_breaks(hdr.group(1))
        if norm_cmp(header_txt) == target:
            return tb
    return None

def con_contrato_from_td1(td1_html: str) -> str:
    if re.search(r"chulo_1\.jpg", td1_html, flags=re.I):
        return "1"
    if re.search(r"chulo_0\.jpg", td1_html, flags=re.I):
        return "0"
    return ""

def extract_items_from_table(table_html: str) -> list[dict]:
    items = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)

    for tr in trs:
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        raw_text = clean_text_preserve_breaks(tds[1])
        if not raw_text:
            continue

        first = raw_text.split("\n", 1)[0]
        mnum = re.match(r"^\s*(\d+)\s*[\.\-]\s*(.*)$", first)
        item_num = mnum.group(1) if mnum else ""

        items.append(
            {
                "item_num": item_num,
                "con_contrato": con_contrato_from_td1(tds[0]),
                "raw_text": raw_text,
            }
        )

    return items

def parse_common_fields(raw: str) -> dict:
    out = {
        "tipo_contenido": "",
        "titulo": "",
        "pais": "",
        "anio": "",
        "fecha": "",
        "idioma": "",
        "ambito": "",
        "medio_divulgacion": "",
        "medio_circulacion": "",
        "lugar_publicacion": "",
        "sitio_web": "",
        "emisora": "",
        "instituciones_participantes": "",
        "autores": "",
    }

    lines = [ln.strip() for ln in raw.split("\n") if ln.strip()]
    first = lines[0] if lines else ""

    # quita "1.-"
    first2 = re.sub(r"^\s*\d+\s*[\.\-]\s*", "", first).strip()

    # "Tipo : Título"
    m_tt = re.match(r"^(.*?)\s*:\s*(.+)$", first2)
    if m_tt:
        out["tipo_contenido"] = norm_spaces(m_tt.group(1))
        out["titulo"] = norm_spaces(m_tt.group(2))
    else:
        out["titulo"] = first2

    # fecha completa
    mf = re.search(r"\b(19\d{2}|20\d{2})-(0\d|1[0-2])-(0\d|[12]\d|3[01])\b", raw)
    if mf:
        out["fecha"] = mf.group(0)

    # año (primer YYYY)
    my = re.search(r"\b(19\d{2}|20\d{2})\b", raw)
    if my:
        out["anio"] = my.group(1)

    # país heurístico (líneas iniciales)
    for ln in lines[:4]:
        mp2 = re.match(r"^([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ\s\.\-]+)\s*,\s*(19\d{2}|20\d{2})\b", ln)
        if mp2:
            out["pais"] = norm_spaces(mp2.group(1))
            if not out["anio"]:
                out["anio"] = mp2.group(2)
            break
        mp = re.match(r"^([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ\s\.\-]+)\s*,\s*$", ln)
        if mp:
            out["pais"] = norm_spaces(mp.group(1))
            break

    # autores
    ma = re.search(r"Autores\s*:\s*(.+)$", raw, flags=re.I)
    if ma:
        out["autores"] = norm_spaces(ma.group(1))

    # sitio web
    ms = re.search(r"Sitio\s+web\s*:\s*(.+)$", raw, flags=re.I)
    if ms:
        out["sitio_web"] = norm_spaces(ms.group(1))

    # emisora
    me = re.search(r"Emisora\s*:\s*(.+)$", raw, flags=re.I)
    if me:
        out["emisora"] = norm_spaces(me.group(1))

    # idioma
    mi = re.search(r"Idioma\s*:\s*(.+)$", raw, flags=re.I)
    if mi:
        out["idioma"] = norm_spaces(mi.group(1))

    # medios
    md = re.search(r"Medio\s+de\s+divulgaci[oó]n\s*:\s*(.+)$", raw, flags=re.I)
    if md:
        out["medio_divulgacion"] = norm_spaces(md.group(1))

    mc = re.search(r"Medio\s+de\s+circulaci[oó]n\s*:\s*(.+)$", raw, flags=re.I)
    if mc:
        out["medio_circulacion"] = norm_spaces(mc.group(1))

    # lugar publicación
    ml = re.search(r"Lugar\s+de\s+publicaci[oó]n\s*:\s*(.+)$", raw, flags=re.I)
    if ml:
        out["lugar_publicacion"] = norm_spaces(ml.group(1))

    # instituciones participantes
    mip = re.search(r"Instituciones\s+participantes\s*:\s*(.+)$", raw, flags=re.I)
    if mip:
        out["instituciones_participantes"] = norm_spaces(mip.group(1))

    # ámbito (si aparece)
    mam = re.search(r"Ambito\s*:\s*([A-Za-z])\b", raw, flags=re.I)
    if mam:
        out["ambito"] = mam.group(1).upper()

    return out

def producto_id_hash(subtipo: str, tipo: str, titulo: str, fecha: str, anio: str, source_url: str) -> str:
    base = "|".join([subtipo, tipo, titulo, fecha, anio, source_url]).strip().lower()
    h = hashlib.sha1(base.encode("utf-8")).hexdigest()[:12].upper()
    return f"DP-{h}"


# =========================
# PUBLIC API
# =========================
def build_csv() -> Path:
    """
    Genera UN SOLO CSV con toda la data DP (AUDIO/IMPRESO/MULTIMEDIA/VIRTUAL).
    """
    extracted_at = datetime.now(timezone.utc).isoformat()

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay HTML en: {HTML_DIR.resolve()}")

    fields = [
        "sesion",
        "subtipo_dp",
        "nombre_grupo",
        "item_num",
        "tipo_contenido",
        "titulo",
        "pais",
        "anio",
        "fecha",
        "idioma",
        "ambito",
        "medio_divulgacion",
        "medio_circulacion",
        "lugar_publicacion",
        "sitio_web",
        "emisora",
        "instituciones_participantes",
        "autores",
        "con_contrato",
        "producto_id",
        "source_url",
        "extracted_at",
        "raw_item_text",
    ]

    rows: list[dict] = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        source_url = guess_source_url(html)
        nombre_grupo = nombre_grupo_from_filename(f)

        for subtipo, title in DP_TABLES:
            table_html = find_table_by_exact_header(html, title)
            if not table_html:
                continue

            items = extract_items_from_table(table_html)
            for it in items:
                raw = it["raw_text"]
                parsed = parse_common_fields(raw)
                pid = producto_id_hash(
                    subtipo=subtipo,
                    tipo=parsed.get("tipo_contenido", ""),
                    titulo=parsed.get("titulo", ""),
                    fecha=parsed.get("fecha", ""),
                    anio=parsed.get("anio", ""),
                    source_url=source_url,
                )

                rows.append(
                    {
                        "sesion": SESION,
                        "subtipo_dp": subtipo,
                        "nombre_grupo": nombre_grupo,
                        "item_num": it.get("item_num", ""),
                        "tipo_contenido": parsed.get("tipo_contenido", ""),
                        "titulo": parsed.get("titulo", ""),
                        "pais": parsed.get("pais", ""),
                        "anio": parsed.get("anio", ""),
                        "fecha": parsed.get("fecha", ""),
                        "idioma": parsed.get("idioma", ""),
                        "ambito": parsed.get("ambito", ""),
                        "medio_divulgacion": parsed.get("medio_divulgacion", ""),
                        "medio_circulacion": parsed.get("medio_circulacion", ""),
                        "lugar_publicacion": parsed.get("lugar_publicacion", ""),
                        "sitio_web": parsed.get("sitio_web", ""),
                        "emisora": parsed.get("emisora", ""),
                        "instituciones_participantes": parsed.get("instituciones_participantes", ""),
                        "autores": parsed.get("autores", ""),
                        "con_contrato": it.get("con_contrato", ""),
                        "producto_id": pid,
                        "source_url": source_url,
                        "extracted_at": extracted_at,
                        "raw_item_text": raw,
                    }
                )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    print(f"✅ DP único CSV: {OUT_CSV} | rows={len(rows)}")
    return OUT_CSV


if __name__ == "__main__":
    build_csv()