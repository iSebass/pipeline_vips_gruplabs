# dp_documentos_trabajo.py
# ------------------------------------------------------------
# Extrae la tabla DP:
# "Documentos de trabajo"
#
# CSV:
# sesion,subcategoria,nombre_grupo,tipo_documento,titulo,anio,nro_paginas,
# instituciones_participantes,url,doi,autores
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

OUT_CSV = OUT_DIR / "dp_documentos_trabajo.csv"

SESION = "Divulgación pública de la ciencia"
SUBCATEGORIA = "Documentos de trabajo"
TARGET_TABLE_TITLE = "Documentos de trabajo"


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
    """Encuentra el <table> que tenga como encabezado (celdaEncabezado) 'Documentos de trabajo'."""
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


def normalize_instituciones(raw_block: str) -> str:
    """
    Convierte bloque multilinea en una sola línea separada por ';'.
    Ej:
      "ALCALDIA...\nUNIDAD CENTRAL...\n"
      -> "ALCALDIA...; UNIDAD CENTRAL..."
    """
    s = unescape(raw_block or "")
    s = s.replace("\r", "\n")
    s = re.sub(r"\s+\n", "\n", s)
    s = re.sub(r"\n\s+", "\n", s)

    parts = []
    for line in s.split("\n"):
        line = line.strip().strip(",")
        if not line:
            continue
        parts.append(line)

    # También puede venir en una sola línea separada por comas
    if len(parts) <= 1:
        s1 = clean_text(raw_block)
        # Split suave por coma si parece lista
        maybe = [p.strip().strip(",") for p in s1.split(",") if p.strip().strip(",")]
        if len(maybe) > 1:
            parts = maybe

    # De-dup preservando orden
    seen = set()
    out = []
    for p in parts:
        key = norm_text(p)
        if key in seen:
            continue
        seen.add(key)
        out.append(p)

    return "; ".join(out)


def parse_documento_td(td_html: str) -> dict:
    """
    TD típico:
      1.- <strong>Documento de trabajo (Working Paper)</strong> : TITULO<br>
      2022,
      Nro. Paginas: 146,
      Instituciones participantes: ... (puede ser multilinea)
      URL: ,
      DOI:
      <br>
      Autores: ...
    """
    raw = unescape(td_html or "")

    # 1) tipo_documento (del <strong>...</strong>)
    tipo_documento = ""
    m_tipo = re.search(r"<strong>\s*(.*?)\s*</strong>", raw, flags=re.I | re.S)
    if m_tipo:
        tipo_documento = clean_text(m_tipo.group(1))

    # 2) titulo: texto después de ":" tras el strong
    # Maneja "...</strong> : TITULO<br>"
    titulo = ""
    m_titulo = re.search(r"</strong>\s*:\s*(.*?)\s*<br\s*/?>", raw, flags=re.I | re.S)
    if m_titulo:
        titulo = clean_text(m_titulo.group(1))
    else:
        # fallback: sin <br>
        m_titulo2 = re.search(r"</strong>\s*:\s*(.+)$", raw, flags=re.I | re.S)
        if m_titulo2:
            titulo = clean_text(m_titulo2.group(1))

    # 3) texto plano para regex
    text = clean_text(raw)

    # 4) anio (primera ocurrencia de 4 dígitos seguida de coma o fin)
    anio = ""
    m_anio = re.search(r"\b(19\d{2}|20\d{2})\b", text)
    if m_anio:
        anio = m_anio.group(1)

    # 5) nro_paginas
    nro_paginas = ""
    m_pag = re.search(r"Nro\.\s*Paginas:\s*([0-9]+)", text, flags=re.I)
    if m_pag:
        nro_paginas = m_pag.group(1).strip()

    # 6) URL y DOI (pueden venir vacíos)
    url = ""
    doi = ""

    m_url = re.search(r"URL:\s*([^,]+)", text, flags=re.I)
    if m_url:
        url = clean_val(m_url.group(1))
        # a veces queda vacío porque el sitio pone "URL: ,"
        url = url.strip().strip(",")

    m_doi = re.search(r"DOI:\s*([^<,]+)", text, flags=re.I)
    if m_doi:
        doi = clean_val(m_doi.group(1)).strip().strip(",")

    # 7) autores
    autores = ""
    m_aut = re.search(r"Autores:\s*(.*)$", text, flags=re.I)
    if m_aut:
        autores = clean_val(m_aut.group(1))

    # 8) instituciones participantes: mejor extraer desde RAW conservando saltos
    instituciones = ""
    # Capturamos desde "Instituciones participantes:" hasta "URL:" o "DOI:" o "<br>" final
    m_inst = re.search(
        r"Instituciones participantes:\s*(.*?)(?:\s*URL:|\s*DOI:|<br\s*/?>|Autores:|$)",
        raw,
        flags=re.I | re.S,
    )
    if m_inst:
        instituciones = normalize_instituciones(m_inst.group(1))

    return {
        "tipo_documento": clean_val(tipo_documento),
        "titulo": clean_val(titulo),
        "anio": clean_val(anio),
        "nro_paginas": clean_val(nro_paginas),
        "instituciones_participantes": clean_val(instituciones),
        "url": clean_val(url),
        "doi": clean_val(doi),
        "autores": clean_val(autores),
    }


def extract_items_from_table(table_html: str) -> list[dict]:
    rows: list[dict] = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)

    for tr in trs:
        # saltar encabezado
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        item = parse_documento_td(tds[1])

        # criterio mínimo: título o año o tipo
        if item.get("titulo") or item.get("anio") or item.get("tipo_documento"):
            rows.append(item)

    return rows


# ========= MAIN =========
def build_csv() -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fieldnames = [
        "sesion",
        "subcategoria",
        "nombre_grupo",
        "tipo_documento",
        "titulo",
        "anio",
        "nro_paginas",
        "instituciones_participantes",
        "url",
        "doi",
        "autores",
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