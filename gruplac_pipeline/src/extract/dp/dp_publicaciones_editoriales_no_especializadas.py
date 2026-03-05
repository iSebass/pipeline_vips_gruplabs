# dp_publicaciones_editoriales_no_especializadas.py
# ------------------------------------------------------------
# Extrae tabla DP:
# "Publicaciones editoriales no especializadas"
#
# CSV:
# sesion,subcategoria,nombre_grupo,tipo_publicacion,titulo,
# anio_presentacion,mes_presentacion,medio_verificacion,publico_objetivo,
# ciudad,genero_literario,tipo,nombre_proyecto,tipo_circulacion,enfoque_diferencial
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

OUT_CSV = OUT_DIR / "dp_publicaciones_editoriales_no_especializadas.csv"

SESION = "Divulgación pública de la ciencia"
SUBCATEGORIA = "Publicaciones editoriales no especializadas"
TARGET_TABLE_TITLE = "Publicaciones editoriales no especializadas"


# ========= HELPERS =========
def norm_text(s: str) -> str:
    s = unescape(s or "")
    s = re.sub(r"\s+", " ", s).strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s


TARGET_NORM = norm_text(TARGET_TABLE_TITLE)


def strip_tags(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html or "")


def clean_text(html: str) -> str:
    txt = unescape(strip_tags(html))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def clean_val(v: str) -> str:
    v = (v or "").strip()
    if v.lower() == "null":
        return ""
    return v


def extract_group_name_from_filename(p: Path) -> str:
    # 01DERECHO_CULTURA_Y_SOCIEDAD.html -> DERECHO CULTURA Y SOCIEDAD
    name = p.stem
    name = re.sub(r"^\d+\s*", "", name)
    name = re.sub(r"^\d+", "", name)
    name = name.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name


def find_target_table(html: str) -> str | None:
    """Encuentra el <table> que tenga encabezado (celdaEncabezado) 'Publicaciones editoriales no especializadas'."""
    tables = re.findall(r"(<table\b[^>]*>.*?</table>)", html, flags=re.I | re.S)
    for tb in tables:
        hdr = re.search(
            r"<td[^>]*class=['\"]celdaEncabezado['\"][^>]*colspan=['\"]2['\"][^>]*>(.*?)</td>",
            tb,
            flags=re.I | re.S,
        )
        if not hdr:
            continue
        hdr_text = clean_text(hdr.group(1))
        if norm_text(hdr_text) == TARGET_NORM:
            return tb
    return None


def _extract(pattern: str, text: str) -> str:
    m = re.search(pattern, text, flags=re.I)
    return m.group(1).strip() if m else ""


def parse_publicacion_td(td_html: str) -> dict:
    """
    TD típico:
      <strong>1. Publicación editorial no especializada:</strong> TITULO
      <br>
      Fecha de presentación: Año: 2022, Mes: Noviembre, medio de verificación: http://...
      <br>
      público objetivo: ..., Ciudad: ..., Género literario: ..., Tipo: ...
      <br>Nombre del proyecto: ..., Tipo de circulación: ...
      <br>Enfoque diferencial: ...
    """
    raw = unescape(td_html or "")

    # tipo_publicacion desde strong (sin número)
    tipo_publicacion = ""
    m_tipo = re.search(r"<strong>\s*\d+\.\s*(.*?)\s*:\s*</strong>", raw, flags=re.I | re.S)
    if m_tipo:
        tipo_publicacion = clean_text(m_tipo.group(1))
    else:
        m_any = re.search(r"<strong>\s*(.*?)\s*</strong>", raw, flags=re.I | re.S)
        if m_any:
            tipo_publicacion = clean_text(m_any.group(1)).rstrip(":").strip()

    # titulo después del </strong>
    titulo = ""
    m_title = re.search(r"</strong>\s*([^<]+)", raw, flags=re.I | re.S)
    if m_title:
        titulo = clean_text(m_title.group(1))

    text = clean_text(raw)

    # Fecha de presentación: Año / Mes / medio verificación
    anio_presentacion = _extract(r"Fecha de presentación:\s*Año:\s*(\d{4})", text)
    mes_presentacion = _extract(r"Fecha de presentación:.*?Mes:\s*([^,]+)", text)
    medio_verificacion = _extract(r"medio de verificación:\s*(\S+)", text)  # URL o token sin espacios

    # público objetivo, ciudad, género literario, tipo (Libro/Revista/...)
    publico_objetivo = _extract(r"p[úu]blico objetivo:\s*([^,]+)", text)
    ciudad = _extract(r"Ciudad:\s*([^,]+)", text)
    genero_literario = _extract(r"Género literario:\s*([^,]+)", text)
    tipo = _extract(r"Tipo:\s*([^,]+)", text)

    # Nombre del proyecto, Tipo de circulación
    nombre_proyecto = _extract(r"Nombre del proyecto:\s*([^,]+)", text)
    tipo_circulacion = _extract(r"Tipo de circulación:\s*([^,]+)", text)

    # Enfoque diferencial: puede estar vacío
    enfoque_diferencial = ""
    m_ed = re.search(r"Enfoque diferencial:\s*(.*)$", text, flags=re.I)
    if m_ed:
        enfoque_diferencial = m_ed.group(1).strip()

    return {
        "tipo_publicacion": clean_val(tipo_publicacion),
        "titulo": clean_val(titulo),
        "anio_presentacion": clean_val(anio_presentacion),
        "mes_presentacion": clean_val(mes_presentacion),
        "medio_verificacion": clean_val(medio_verificacion),
        "publico_objetivo": clean_val(publico_objetivo),
        "ciudad": clean_val(ciudad),
        "genero_literario": clean_val(genero_literario),
        "tipo": clean_val(tipo),
        "nombre_proyecto": clean_val(nombre_proyecto),
        "tipo_circulacion": clean_val(tipo_circulacion),
        "enfoque_diferencial": clean_val(enfoque_diferencial),
    }


def extract_items(table_html: str) -> list[dict]:
    rows: list[dict] = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        item = parse_publicacion_td(tds[1])
        if item.get("titulo") or item.get("anio_presentacion"):
            rows.append(item)

    return rows


# ========= MAIN =========
def build_csv() -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fieldnames = [
        "sesion",
        "subcategoria",
        "nombre_grupo",
        "tipo_publicacion",
        "titulo",
        "anio_presentacion",
        "mes_presentacion",
        "medio_verificacion",
        "publico_objetivo",
        "ciudad",
        "genero_literario",
        "tipo",
        "nombre_proyecto",
        "tipo_circulacion",
        "enfoque_diferencial",
    ]

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe HTML_DIR: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay .html en: {HTML_DIR.resolve()}")

    all_rows: list[dict] = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        nombre_grupo = extract_group_name_from_filename(f)

        table_html = find_target_table(html)
        if not table_html:
            continue

        items = extract_items(table_html)
        if not items:
            continue

        for it in items:
            all_rows.append(
                {
                    "sesion": SESION,
                    "subcategoria": SUBCATEGORIA,
                    "nombre_grupo": nombre_grupo,
                    **it,
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(all_rows)

    print(f"✅ OK -> {OUT_CSV} | rows={len(all_rows)} | extracted_at={extracted_at}")


if __name__ == "__main__":
    build_csv()