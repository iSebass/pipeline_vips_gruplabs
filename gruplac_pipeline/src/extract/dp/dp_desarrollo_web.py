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

OUT_CSV = OUT_DIR / "dp_desarrollo_web.csv"

DP_TABLES = [
    ("DESARROLLO_WEB", "Desarrollo web"),
]


# =========================
# HELPERS (igual estilo dp_contenidos.py)
# =========================
_BR_RE = re.compile(r"(?i)<br\s*/?>")
_TAG_RE = re.compile(r"<[^>]+>")

def norm_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()

def norm_cmp(s: str) -> str:
    return norm_spaces(s).lower()

def clean_text_preserve_breaks(html: str) -> str:
    """
    Convierte HTML->texto preservando saltos de línea donde haya <br>.
    Igual que tu extractor dp_contenidos.py
    """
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
    """
    Encuentra el <table> cuyo header sea exactamente el texto 'title'
    usando la celda celdaEncabezado, igual que tus scripts.
    """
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
    """
    Por consistencia con tu modelo: detecta chulo_1.jpg / chulo_0.jpg.
    Si esta tabla no lo trae, quedará vacío y no pasa nada.
    """
    if re.search(r"chulo_1\.jpg", td1_html, flags=re.I):
        return "1"
    if re.search(r"chulo_0\.jpg", td1_html, flags=re.I):
        return "0"
    return ""

def extract_items_from_table(table_html: str) -> list[dict]:
    """
    Igual patrón: por cada TR toma td[1] como contenido y lo limpia.
    """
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


# =========================
# PARSER específico Desarrollo web
# =========================
def parse_desarrollo_web_fields(raw: str) -> dict:
    """
    Extrae campos estables del texto observado:
    Año: 2017, Mes: Septiembre, medio de verificación: https://..., etc.

    Importante:
    - No intentamos "parsear todo" perfecto; sacamos lo útil y estable.
    - raw_item_text se conserva SIEMPRE.
    """
    out = {
        "tipo_producto_base": "Desarrollo web",
        "tipo": "",                 # "Página web" (si aparece como Tipo:)
        "nombre_proyecto": "",
        "anio": "",
        "mes": "",
        "fecha_presentacion": "",   # YYYY-MM-01 si podemos mapear mes
        "medio_verificacion": "",
        "publico_objetivo": "",
        "ciudad": "",
        "genero_literario": "",
        "tipo_circulacion": "",
        "componente_digital": "",
        "enfoque_diferencial": "",
    }

    txt = raw or ""

    # Año
    my = re.search(r"\bAño:\s*(\d{4})\b", txt, flags=re.I)
    if my:
        out["anio"] = my.group(1)

    # Mes (palabra)
    mm = re.search(r"\bMes:\s*([A-Za-zÁÉÍÓÚáéíóúñÑ]+)\b", txt, flags=re.I)
    if mm:
        out["mes"] = mm.group(1)

    # Medio verificación
    mv = re.search(r"medio de verificación:\s*([^,\n]+)", txt, flags=re.I)
    if mv:
        out["medio_verificacion"] = norm_spaces(mv.group(1))

    # Público objetivo
    mpo = re.search(r"público objetivo:\s*([^,\n]+)", txt, flags=re.I)
    if mpo:
        out["publico_objetivo"] = norm_spaces(mpo.group(1))

    # Ciudad
    mc = re.search(r"\bCiudad:\s*([^,\n]+)", txt, flags=re.I)
    if mc:
        out["ciudad"] = norm_spaces(mc.group(1))

    # Género literario
    mg = re.search(r"Género literario:\s*([^,\n]+)", txt, flags=re.I)
    if mg:
        out["genero_literario"] = norm_spaces(mg.group(1))

    # Nombre del proyecto (puede contener comas)
    mnp = re.search(
        r"Nombre del proyecto:\s*(.*?)\s*,\s*Tipo de circulación:",
        txt,
        flags=re.I | re.S,
    )
    if mnp:
        out["nombre_proyecto"] = norm_spaces(mnp.group(1))

    # Tipo de circulación
    mtc = re.search(r"Tipo de circulación:\s*([^,\n]+)", txt, flags=re.I)
    if mtc:
        out["tipo_circulacion"] = norm_spaces(mtc.group(1))

    # Tipo: Página web
    mt = re.search(r"\bTipo:\s*([^,\n]+)", txt, flags=re.I)
    if mt:
        out["tipo"] = norm_spaces(mt.group(1))

    # Componente digital
    mcd = re.search(r"Componente digital:\s*([^,\n]+)", txt, flags=re.I)
    if mcd:
        out["componente_digital"] = norm_spaces(mcd.group(1))

    # Enfoque diferencial (a veces vacío)
    med = re.search(r"Enfoque diferencial:\s*(.*)$", txt, flags=re.I)
    if med:
        val = norm_spaces(med.group(1))
        out["enfoque_diferencial"] = val

    # Fecha presentacion normalizada (YYYY-MM-01)
    if out["anio"] and out["mes"]:
        meses = {
            "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
            "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
            "septiembre": 9, "setiembre": 9,
            "octubre": 10, "noviembre": 11, "diciembre": 12
        }
        mes_num = meses.get(out["mes"].lower())
        if mes_num:
            out["fecha_presentacion"] = f"{out['anio']}-{mes_num:02d}-01"

    return out


def producto_id_hash(subtipo: str, tipo: str, nombre_proyecto: str, anio: str, source_url: str) -> str:
    base = "|".join([subtipo, tipo, nombre_proyecto, anio, source_url]).strip().lower()
    h = hashlib.sha1(base.encode("utf-8")).hexdigest()[:12].upper()
    return f"DP-{h}"


# =========================
# PUBLIC API
# =========================
def build_csv() -> Path:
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
        "tipo_producto_base",
        "tipo",
        "nombre_proyecto",
        "anio",
        "mes",
        "fecha_presentacion",
        "medio_verificacion",
        "publico_objetivo",
        "ciudad",
        "genero_literario",
        "tipo_circulacion",
        "componente_digital",
        "enfoque_diferencial",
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
                parsed = parse_desarrollo_web_fields(raw)

                pid = producto_id_hash(
                    subtipo=subtipo,
                    tipo=parsed.get("tipo", ""),
                    nombre_proyecto=parsed.get("nombre_proyecto", ""),
                    anio=parsed.get("anio", ""),
                    source_url=source_url,
                )

                rows.append(
                    {
                        "sesion": SESION,
                        "subtipo_dp": subtipo,
                        "nombre_grupo": nombre_grupo,
                        "item_num": it.get("item_num", ""),
                        "tipo_producto_base": parsed.get("tipo_producto_base", ""),
                        "tipo": parsed.get("tipo", ""),
                        "nombre_proyecto": parsed.get("nombre_proyecto", ""),
                        "anio": parsed.get("anio", ""),
                        "mes": parsed.get("mes", ""),
                        "fecha_presentacion": parsed.get("fecha_presentacion", ""),
                        "medio_verificacion": parsed.get("medio_verificacion", ""),
                        "publico_objetivo": parsed.get("publico_objetivo", ""),
                        "ciudad": parsed.get("ciudad", ""),
                        "genero_literario": parsed.get("genero_literario", ""),
                        "tipo_circulacion": parsed.get("tipo_circulacion", ""),
                        "componente_digital": parsed.get("componente_digital", ""),
                        "enfoque_diferencial": parsed.get("enfoque_diferencial", ""),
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

    print(f"✅ DP Desarrollo web CSV: {OUT_CSV} | rows={len(rows)}")
    return OUT_CSV


if __name__ == "__main__":
    build_csv()