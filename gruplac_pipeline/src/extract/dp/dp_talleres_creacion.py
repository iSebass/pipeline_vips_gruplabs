# dp_talleres_creacion.py
# ------------------------------------------------------------
# Extrae la tabla DP:
# "Talleres de Creación"
#
# CSV:
# sesion,subcategoria,nombre_grupo,nombre_taller,tipo_taller,participacion,
# fecha_inicio,fecha_fin,anio,lugar_realizacion,ambito,distincion_obtenida,mecanismo_seleccion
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

OUT_CSV = OUT_DIR / "dp_talleres_creacion.csv"

SESION = "Divulgación pública de la ciencia"
SUBCATEGORIA = "Talleres de Creación"
TARGET_TABLE_TITLE = "Talleres de Creación"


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
    """Busca el <table> que tenga como encabezado EXACTO (normalizado) 'Talleres de Creación'."""
    tables = re.findall(r"(<table\b[^>]*>.*?</table>)", html, flags=re.I | re.S)
    for tb in tables:
        headers = re.findall(
            r"<td[^>]*class=['\"]celdaEncabezado['\"][^>]*colspan=['\"]2['\"][^>]*>(.*?)</td>",
            tb,
            flags=re.I | re.S,
        )
        for h in headers:
            if norm_text(clean_text(h)) == TARGET_NORM:
                return tb
    return None


def extract_field(pattern: str, text: str) -> str:
    m = re.search(pattern, text, flags=re.I)
    return m.group(1).strip() if m else ""


def parse_taller_td(td_html: str) -> dict:
    """
    TD típico:
      Nombre del taller: X ,Tipo de taller: Y,Participación: Z <br>
      Fecha de inicio: 2023-08-17,Fecha de finalización: 2023-08-17<br>
      Lugar de realización: ...<br>
      Ámbito: Local,Distinción obtenida: ..., Mecanismo de selección: ...
    """
    raw = unescape(td_html or "")

    # Normalizamos br como separador " " (el clean_text ya colapsa)
    text = clean_text(raw)

    nombre_taller = extract_field(r"Nombre del taller:\s*([^,]+)", text)
    tipo_taller = extract_field(r"Tipo de taller:\s*([^,]+)", text)
    participacion = extract_field(r"Participación:\s*([^<,]+)", text)

    fecha_inicio = extract_field(r"Fecha de inicio:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", text)
    fecha_fin = extract_field(r"Fecha de finalización:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", text)

    lugar = extract_field(r"Lugar de realización:\s*(.+?)(?:\s+Ámbito:|$)", text)
    ambito = extract_field(r"Ámbito:\s*([^,]+)", text)

    distincion = extract_field(r"Distinción obtenida:\s*([^,]+)", text)
    mecanismo = extract_field(r"Mecanismo de selección:\s*(.+)$", text)

    anio = ""
    if fecha_inicio and re.match(r"^\d{4}-\d{2}-\d{2}$", fecha_inicio):
        anio = fecha_inicio[:4]

    return {
        "nombre_taller": clean_val(nombre_taller),
        "tipo_taller": clean_val(tipo_taller),
        "participacion": clean_val(participacion),
        "fecha_inicio": clean_val(fecha_inicio),
        "fecha_fin": clean_val(fecha_fin),
        "anio": clean_val(anio),
        "lugar_realizacion": clean_val(lugar),
        "ambito": clean_val(ambito),
        "distincion_obtenida": clean_val(distincion),
        "mecanismo_seleccion": clean_val(mecanismo),
    }


def extract_items_from_table(table_html: str) -> list[dict]:
    rows: list[dict] = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        # descartamos filas de encabezados
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        item = parse_taller_td(tds[1])

        # criterio mínimo: que tenga nombre_taller o fecha_inicio
        if item.get("nombre_taller") or item.get("fecha_inicio"):
            rows.append(item)

    return rows


# ========= MAIN =========
def build_csv() -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fieldnames = [
        "sesion",
        "subcategoria",
        "nombre_grupo",
        "nombre_taller",
        "tipo_taller",
        "participacion",
        "fecha_inicio",
        "fecha_fin",
        "anio",
        "lugar_realizacion",
        "ambito",
        "distincion_obtenida",
        "mecanismo_seleccion",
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

        items = extract_items_from_table(table_html)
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