# gnc_articulos_publicados.py
# ---------------------------------------------------------------------------
# GNC (Generación de Nuevo Conocimiento) - Artículos publicados
# Lee los HTML locales y extrae:
# sesion, subcategoria, nombre_grupo, item_num, tipo_articulo, titulo,
# pais, revista, issn, anio, volumen, fasciculo, pag_inicio, pag_fin,
# doi, autores_raw, source_html, extracted_at
# ---------------------------------------------------------------------------

from __future__ import annotations

import csv
import re
import unicodedata
from datetime import datetime
from html import unescape
from pathlib import Path
from typing import List, Optional


# ============== CONFIG ==============
HTML_DIR = Path("data/raw/grupos_detalle")
OUT_CSV = Path("data/clean/gnc/gnc_articulos_publicados.csv")

SESION = "Generación de nuevo conocimiento"
SUBCATEGORIA = "Artículos publicados"
TABLA_OBJETIVO = "Artículos publicados"


# ============== UTILS ==============
def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def norm_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def strip_accents(s: str) -> str:
    if not s:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def clean_html_to_text(s: str) -> str:
    """Remueve tags HTML y normaliza espacios."""
    s = unescape(s or "")
    # <br>, <br/>, <br />
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
    # cualquier otro tag
    s = re.sub(r"<[^>]+>", " ", s)
    return norm_spaces(s)


def group_name_from_filename(path: Path) -> str:
    # quita prefijo 01..16 y convierte underscores a espacios
    stem = path.stem
    stem = re.sub(r"^\d{2}", "", stem)
    stem = stem.lstrip("_- ")
    stem = stem.replace("_", " ")
    return norm_spaces(stem)


def find_table_html(full_html: str, header_text: str) -> Optional[str]:
    """
    Ubica el <table> que contiene el encabezado:
      <td class="celdaEncabezado"...>Artículos publicados</td>
    y retorna el bloque completo de la tabla.
    """
    # tolerante a espacios y mayúsc/minúsc
    header_re = re.compile(
        r'<td[^>]*class\s*=\s*["\']?celdaEncabezado["\']?[^>]*>\s*'
        + re.escape(header_text).replace(" ", r"\s*")
        + r"\s*</td>",
        flags=re.IGNORECASE,
    )
    m = header_re.search(full_html)

    if not m:
        # fallback tolerante (acentos/espacios)
        h_plain = strip_accents(header_text).lower()
        haystack = strip_accents(unescape(full_html)).lower()
        if h_plain not in haystack:
            return None

        # fallback específico (Articulos/Artículos)
        m2 = re.search(
            r'<td[^>]*class\s*=\s*["\']?celdaEncabezado["\']?[^>]*>\s*Art[ií]culos\s+public',
            full_html,
            flags=re.IGNORECASE,
        )
        if not m2:
            return None
        m = m2

    start = full_html.rfind("<table", 0, m.start())
    if start == -1:
        return None

    end = full_html.find("</table>", m.end())
    if end == -1:
        return None

    return full_html[start : end + len("</table>")]


def extract_item_tds(table_html: str) -> List[str]:
    """
    Extrae el HTML interno del TD de contenido (celdas0/celdas1).
    Los TDs de alineación (celdas_0/celdas_1, con guion bajo) se omiten
    intencionalmente: solo contienen imagen/icono, no datos.
    """
    # Solo "celdas1" y "celdas0" (sin guion bajo) son los TDs de datos.
    # "celdas_1" y "celdas_0" (con guion bajo) son los TDs de alineación.
    td_re = re.compile(
        r"<td[^>]*\bclass\s*=\s*([\"']?)celdas[01]\1[^>]*>\s*(.*?)\s*</td>\s*</tr>",
        flags=re.IGNORECASE | re.DOTALL,
    )
    return [m.group(2) for m in td_re.finditer(table_html)]


def split_pages(pages_raw: str) -> tuple[str, str]:
    """
    pages_raw ejemplo: "436 - 458" | "26 - ," | "26 -" | "89 - 93"
    Retorna (inicio, fin) como strings (vacío si no hay).
    """
    pr = norm_spaces(pages_raw).strip(" ,")
    if not pr:
        return "", ""
    if "-" not in pr:
        return pr, ""
    a, b = pr.split("-", 1)
    return norm_spaces(a).strip(" ,"), norm_spaces(b).strip(" ,")


def parse_biblio_line(raw_text: str) -> dict:
    """
    Intenta extraer país, revista, issn, año, volumen, fasciculo, páginas, doi
    desde el bloque bibliográfico.
    Ej:
      "España, SORTUZ ISSN: 1988-0847, 2024 vol:14 fasc: 2 págs: 436 - 458, DOI:..."
    """
    t = norm_spaces(raw_text)

    # país = antes de primera coma
    pais = ""
    if "," in t:
        pais = norm_spaces(t.split(",", 1)[0])

    # revista = entre primera coma y 'ISSN:'
    revista = ""
    m_rev = re.search(r"^[^,]+,\s*(.*?)\s*ISSN\s*:\s*", t, flags=re.IGNORECASE)
    if m_rev:
        revista = norm_spaces(m_rev.group(1))

    # issn
    m_issn = re.search(r"ISSN\s*:\s*([0-9Xx\-]+)", t)
    issn = norm_spaces(m_issn.group(1)) if m_issn else ""

    # año: buscar DESPUÉS del ISSN para no capturar el año del ISSN mismo
    # Ej: "ISSN: 1988-0847, 2024 vol:..." → captura 2024, no 1988
    m_anio = re.search(r"ISSN\s*:\s*[^\s,]+[,\s]+((?:19|20)\d{2})\b", t, re.IGNORECASE)
    if not m_anio:
        m_anio = re.search(r"\b((?:19|20)\d{2})\b", t)
    anio = m_anio.group(1) if m_anio else ""

    # volumen / fasc
    m_vol = re.search(r"\bvol\s*:\s*([^\s,]+)", t, flags=re.IGNORECASE)
    volumen = norm_spaces(m_vol.group(1)) if m_vol else ""

    m_fasc = re.search(r"\bfasc\s*:\s*([^\s,]+)", t, flags=re.IGNORECASE)
    fasciculo = norm_spaces(m_fasc.group(1)) if m_fasc else ""

    # páginas
    # "págs: 436 - 458" o "pags:" o "págs:" (html puede venir con entidades)
    m_pag = re.search(r"p[aá]gs?\s*:\s*([^,]+)", t, flags=re.IGNORECASE)
    pag_inicio, pag_fin = split_pages(m_pag.group(1)) if m_pag else ("", "")

    # doi (en línea a veces viene como "... DOI:10.xxx" o "DOI: http://..."
    m_doi = re.search(r"\bDOI\s*:\s*([^\s,]+)", t, flags=re.IGNORECASE)
    doi = norm_spaces(m_doi.group(1)) if m_doi else ""

    return {
        "pais": pais,
        "revista": revista,
        "issn": issn,
        "anio": anio,
        "volumen": volumen,
        "fasciculo": fasciculo,
        "pag_inicio": pag_inicio,
        "pag_fin": pag_fin,
        "doi": doi,
    }


def parse_item(item_html: str) -> dict:
    """
    Parsea un ítem de Artículos publicados desde el HTML del TD.
    En tu fragmento típico:
      "1.- <strong>Publicado en revista especializada:</strong> Titulo<br>
       País, REVISTA ISSN: xxxx, 2024 vol:14 fasc: 2 págs: 436 - 458, <strong>DOI:</strong>10...
       <br>Autores: ..."
    """
    raw = item_html

    # item_num (ej: "1.-")
    m_num = re.search(r"^\s*(\d+)\s*\.-", raw)
    item_num = m_num.group(1) if m_num else ""

    # tipo + título (después del strong y :)
    m_tt = re.search(
        r"<strong>\s*([^<]+?)\s*</strong>\s*(.*?)\s*<br",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    tipo_articulo = ""
    titulo = ""
    if m_tt:
        tipo_articulo = norm_spaces(unescape(m_tt.group(1))).rstrip(":")
        # el título suele venir después del </strong>
        titulo = norm_spaces(clean_html_to_text(m_tt.group(2)))
        # Si quedó vacío, intentar otra heurística (después de </strong>)
        if not titulo:
            m_title2 = re.search(r"</strong>\s*(.*?)\s*<br", raw, flags=re.IGNORECASE | re.DOTALL)
            titulo = norm_spaces(clean_html_to_text(m_title2.group(1))) if m_title2 else ""

    # Dividir por <br> para obtener segmentos lógicos preservando la separación
    # entre la línea del título y la línea bibliográfica.
    # (clean_html_to_text colapsa \n → no sirve para split aquí)
    br_segments = re.split(r"<br\s*/?>", raw, flags=re.IGNORECASE)
    text_segs = []
    for seg in br_segments:
        t_seg = norm_spaces(re.sub(r"<[^>]+>", " ", unescape(seg)))
        if t_seg:
            text_segs.append(t_seg)

    # línea bibliográfica: segmento con ISSN o vol: o págs
    biblio_candidate = ""
    for seg in text_segs:
        seg_low = strip_accents(seg).lower()
        if "issn" in seg_low or "vol:" in seg_low or "pags" in seg_low:
            biblio_candidate = seg
            break

    biblio = parse_biblio_line(biblio_candidate) if biblio_candidate else {
        "pais": "", "revista": "", "issn": "", "anio": "", "volumen": "",
        "fasciculo": "", "pag_inicio": "", "pag_fin": "", "doi": ""
    }

    # DOI alternativo: <strong>DOI:</strong>10.xxx
    # Solo captura si hay contenido real (no solo espacios) inmediatamente después del tag.
    m_doi2 = re.search(
        r"<strong>\s*DOI\s*:\s*</strong>\s*([^\s<][^<\n\r]*)",
        raw,
        flags=re.IGNORECASE,
    )
    doi2 = norm_spaces(unescape(m_doi2.group(1))) if m_doi2 else ""
    doi = doi2 if doi2 else biblio["doi"]

    # autores_raw
    m_aut = re.search(r"Autores\s*:\s*(.*)$", raw, flags=re.IGNORECASE | re.DOTALL)
    autores_raw = clean_html_to_text(m_aut.group(1)) if m_aut else ""

    return {
        "item_num": item_num,
        "tipo_articulo": tipo_articulo,
        "titulo": titulo,
        "pais": biblio["pais"],
        "revista": biblio["revista"],
        "issn": biblio["issn"],
        "anio": biblio["anio"],
        "volumen": biblio["volumen"],
        "fasciculo": biblio["fasciculo"],
        "pag_inicio": biblio["pag_inicio"],
        "pag_fin": biblio["pag_fin"],
        "doi": doi,
        "autores_raw": autores_raw,
    }


# ============== PIPELINE ==============
HEADER = [
    "sesion",
    "subcategoria",
    "nombre_grupo",
    "item_num",
    "tipo_articulo",
    "titulo",
    "pais",
    "revista",
    "issn",
    "anio",
    "volumen",
    "fasciculo",
    "pag_inicio",
    "pag_fin",
    "doi",
    "autores_raw",
    "source_html",
    "extracted_at",
]


def build_csv(html_dir: Path = HTML_DIR, out_csv: Path = OUT_CSV) -> Path:
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    extracted_at = now_iso()

    html_files = sorted(html_dir.glob("*.html"))
    for fp in html_files:
        full_html = fp.read_text(encoding="utf-8", errors="ignore")

        table_html = find_table_html(full_html, TABLA_OBJETIVO)
        if not table_html:
            continue

        nombre_grupo = group_name_from_filename(fp)
        items = extract_item_tds(table_html)

        for item_td_html in items:
            d = parse_item(item_td_html)
            if not d.get("titulo") and not d.get("tipo_articulo"):
                continue

            rows.append({
                "sesion": SESION,
                "subcategoria": SUBCATEGORIA,
                "nombre_grupo": nombre_grupo,
                **d,
                "source_html": fp.name,
                "extracted_at": extracted_at,
            })

    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        w.writerows(rows)

    print("[OK] GNC - Artículos publicados")
    print(f"     HTML_DIR     : {html_dir}")
    print(f"     OUT_CSV      : {out_csv}")
    print(f"     files_total  : {len(html_files)}")
    print(f"     items_total  : {len(rows)}")
    print(f"     extracted_at : {extracted_at}")

    return out_csv


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Extractor GNC - Artículos publicados")
    parser.add_argument("--html-dir", default=str(HTML_DIR), help="Carpeta con los HTML de grupos")
    parser.add_argument("--out", default=str(OUT_CSV), help="Ruta CSV de salida")
    args = parser.parse_args()

    build_csv(Path(args.html_dir), Path(args.out))