# dp_consultorias_cientifico_tecnologicas.py
# ------------------------------------------------------------
# Extrae tabla DP:
# "Consultorías científico-tecnológicas"
#
# CSV:
# sesion,subcategoria,nombre_grupo,tipo_consultoria,titulo,
# anio_inicio,mes_inicio,anio_fin,mes_fin,idioma,ciudad,
# disponibilidad,duracion,numero_contrato,institucion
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

OUT_CSV = OUT_DIR / "dp_consultorias_cientifico_tecnologicas.csv"

SESION = "Divulgación pública de la ciencia"
SUBCATEGORIA = "Consultorías científico-tecnológicas"
TARGET_TABLE_TITLE = "Consultorías científico-tecnológicas"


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
    name = p.stem
    name = re.sub(r"^\d+\s*", "", name)
    name = re.sub(r"^\d+", "", name)
    name = name.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name


def find_target_table(html: str) -> str | None:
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


def parse_consultoria_td(td_html: str) -> dict:
    raw = unescape(td_html or "")

    # tipo_consultoria desde strong: "1. Consultoría científica:"
    tipo_consultoria = ""
    m_strong = re.search(r"<strong>\s*\d+\.\s*(.*?)\s*:\s*</strong>", raw, flags=re.I | re.S)
    if m_strong:
        tipo_consultoria = clean_text(m_strong.group(1))
    else:
        m_any = re.search(r"<strong>\s*(.*?)\s*</strong>", raw, flags=re.I | re.S)
        if m_any:
            tipo_consultoria = clean_text(m_any.group(1)).rstrip(":").strip()

    # titulo después del </strong>
    titulo = ""
    m_title = re.search(r"</strong>\s*([^<]+)", raw, flags=re.I | re.S)
    if m_title:
        titulo = clean_text(m_title.group(1))

    text = clean_text(raw)

    # Años/Meses inicio-fin
    anio_inicio = ""
    mes_inicio = ""
    anio_fin = ""
    mes_fin = ""
    m_periodo = re.search(
        r"Año de inicio:\s*(\d{4})\s*,\s*Mes de inicio:\s*([0-9]{1,2})\s*,\s*Año de fin:\s*(\d{4})\s*,\s*Mes de fin:\s*([0-9]{1,2})",
        text,
        flags=re.I,
    )
    if m_periodo:
        anio_inicio, mes_inicio, anio_fin, mes_fin = [g.strip() for g in m_periodo.groups()]
    else:
        m_ai = re.search(r"Año de inicio:\s*(\d{4})", text, flags=re.I)
        if m_ai:
            anio_inicio = m_ai.group(1).strip()
        m_mi = re.search(r"Mes de inicio:\s*([0-9]{1,2})", text, flags=re.I)
        if m_mi:
            mes_inicio = m_mi.group(1).strip()
        m_af = re.search(r"Año de fin:\s*(\d{4})", text, flags=re.I)
        if m_af:
            anio_fin = m_af.group(1).strip()
        m_mf = re.search(r"Mes de fin:\s*([0-9]{1,2})", text, flags=re.I)
        if m_mf:
            mes_fin = m_mf.group(1).strip()

    # Idioma / Ciudad / Disponibilidad / Duración
    idioma = ""
    ciudad = ""
    disponibilidad = ""
    duracion = ""

    m_id = re.search(r"Idioma:\s*([^,]+)", text, flags=re.I)
    if m_id:
        idioma = m_id.group(1).strip()

    m_ci = re.search(r"Ciudad:\s*([^,]+)", text, flags=re.I)
    if m_ci:
        ciudad = m_ci.group(1).strip()

    m_disp = re.search(r"Disponibilidad:\s*([^,]+)", text, flags=re.I)
    if m_disp:
        disponibilidad = m_disp.group(1).strip()

    m_dur = re.search(r"Duración:\s*([0-9]+)", text, flags=re.I)
    if m_dur:
        duracion = m_dur.group(1).strip()

    # Número contrato / Institución
    numero_contrato = ""
    institucion = ""

    m_nc = re.search(r"Número del contrato:\s*([^,]+)", text, flags=re.I)
    if m_nc:
        numero_contrato = m_nc.group(1).strip()

    m_inst = re.search(r"Institución en la cual prestó el servicio:\s*(.*)$", text, flags=re.I)
    if m_inst:
        institucion = m_inst.group(1).strip()

    return {
        "tipo_consultoria": clean_val(tipo_consultoria),
        "titulo": clean_val(titulo),
        "anio_inicio": clean_val(anio_inicio),
        "mes_inicio": clean_val(mes_inicio),
        "anio_fin": clean_val(anio_fin),
        "mes_fin": clean_val(mes_fin),
        "idioma": clean_val(idioma),
        "ciudad": clean_val(ciudad),
        "disponibilidad": clean_val(disponibilidad),
        "duracion": clean_val(duracion),
        "numero_contrato": clean_val(numero_contrato),
        "institucion": clean_val(institucion),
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
        item = parse_consultoria_td(tds[1])
        if item.get("titulo") or item.get("tipo_consultoria"):
            rows.append(item)
    return rows


# ========= MAIN =========
def build_csv() -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fieldnames = [
        "sesion",
        "subcategoria",
        "nombre_grupo",
        "tipo_consultoria",
        "titulo",
        "anio_inicio",
        "mes_inicio",
        "anio_fin",
        "mes_fin",
        "idioma",
        "ciudad",
        "disponibilidad",
        "duracion",
        "numero_contrato",
        "institucion",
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