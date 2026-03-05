# src/extract/grupos_master.py
# -*- coding: utf-8 -*-

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Optional
from urllib.parse import urlparse, parse_qs

PIPELINE_VERSION = "gruplac_pipeline/v1.0"

# INPUTS (local)
LISTADO_DIR = Path("data/raw/grupos_listado")
DETALLE_DIR = Path("data/raw/grupos_detalle")

# OUTPUT
OUT_DIR = Path("data/clean/grupos")
OUT_CSV = OUT_DIR / "grupos_master.csv"

# Fuente oficial (NO ruta local)
SOURCE_URL_LISTADO = (
    "https://scienti.minciencias.gov.co/ciencia-war/"
    "busquedaGrupoXInstitucionGrupos.do?"
    "codInst=935&sglPais=&sgDepartamento=&maxRows=50"
    "&grupos_tr_=true&grupos_p_=1&grupos_mr_=50"
)

DETALLE_URL_TEMPLATE = "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={nro}"


def _require_bs4():
    try:
        from bs4 import BeautifulSoup  # type: ignore
        return BeautifulSoup
    except Exception as e:
        raise RuntimeError("Falta bs4. Instala: pip install beautifulsoup4") from e


def now_iso_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text_any_encoding(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def normalize_space(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def strip_categoria_prefix(s: str) -> str:
    s = normalize_space(s)
    s = re.sub(r"^Categor[ií]a\s+", "", s, flags=re.IGNORECASE)
    return s.strip()


def extract_nro_from_url(url: str) -> str:
    try:
        q = parse_qs(urlparse(url).query)
        return (q.get("nro", [""])[0] or "").strip()
    except Exception:
        return ""


def remove_leading_index(line: str) -> str:
    line = normalize_space(line)
    line = re.sub(r"^\d+\s*[\.\-]\s*", "", line)   # 1.- ...
    line = re.sub(r"^\d+\s*[\)\.]\s*", "", line)   # 1) ... / 1. ...
    return line.strip(" -–—\t")


def parse_listado_grupos(html: str) -> List[Dict]:
    BeautifulSoup = _require_bs4()
    soup = BeautifulSoup(html, "html.parser")

    tbody = soup.find("tbody", {"class": "tbody"})
    if not tbody:
        for tb in soup.find_all("tbody"):
            if tb.find("tr", id=re.compile(r"^grupos_row\d+$")):
                tbody = tb
                break
    if not tbody:
        return []

    out = []
    for tr in tbody.find_all("tr", id=re.compile(r"^grupos_row\d+$")):
        tds = tr.find_all("td")
        if len(tds) < 8:
            continue

        orden_txt = normalize_space(tds[0].get_text())
        if not orden_txt.isdigit():
            continue
        orden = int(orden_txt)

        cod_grupo = normalize_space(tds[1].get_text())

        a_grupo = tds[2].find("a")
        nombre_grupo = normalize_space(a_grupo.get_text() if a_grupo else tds[2].get_text())
        url_grupo = (a_grupo.get("href", "").strip() if a_grupo else "")
        nro = extract_nro_from_url(url_grupo)

        a_lider = tds[3].find("a")
        lider = normalize_space(a_lider.get_text() if a_lider else tds[3].get_text())

        categoria = strip_categoria_prefix(tds[6].get_text())
        clasificado_en = normalize_space(tds[7].get_text())

        out.append(
            {
                "orden_scienti": orden,
                "nro_gruplac": nro,
                "cod_grupo": cod_grupo,
                "nombre_grupo": nombre_grupo,
                "lider_nombre": lider,
                "categoria": categoria,
                "clasificado_en": clasificado_en,
            }
        )
    return out


def parse_lineas_investigacion_from_detalle(html: str) -> List[str]:
    BeautifulSoup = _require_bs4()
    soup = BeautifulSoup(html, "html.parser")

    needle = "Líneas de investigación declaradas por el grupo"
    target = None
    for table in soup.find_all("table"):
        head_td = table.find("td", class_=re.compile(r"celdaEncabezado", re.IGNORECASE))
        head_txt = normalize_space(head_td.get_text() if head_td else "")
        if needle.lower() in head_txt.lower():
            target = table
            break

    if not target:
        return []

    lineas = []
    for tr in target.find_all("tr"):
        td = tr.find("td")
        if not td:
            continue
        cls = " ".join(td.get("class", [])).lower()
        if "celdaencabezado" in cls:
            continue
        txt = normalize_space(td.get_text())
        if not txt:
            continue
        txt = remove_leading_index(txt)
        if txt:
            lineas.append(txt)

    # dedup preservando orden
    seen = set()
    out = []
    for x in lineas:
        k = x.lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(x)
    return out


def find_detalle_file_by_orden(orden: int) -> Optional[Path]:
    prefix = f"{orden:02d}"
    matches = sorted(DETALLE_DIR.glob(f"{prefix}*.html"))
    return matches[0] if matches else None


def build_master() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    listado_files = sorted(LISTADO_DIR.glob("grupos_institucion_935*.html"))
    if not listado_files:
        raise FileNotFoundError(
            f"No encontré HTMLs en {LISTADO_DIR}. Ej: grupos_institucion_935.html"
        )

    # unir + dedup por cod_grupo preservando primer orden
    rows_all: List[Dict] = []
    seen_cod = set()
    for fp in listado_files:
        rows = parse_listado_grupos(read_text_any_encoding(fp))
        for r in rows:
            cod = r.get("cod_grupo", "")
            if not cod or cod in seen_cod:
                continue
            seen_cod.add(cod)
            rows_all.append(r)

    rows_all.sort(key=lambda x: int(x.get("orden_scienti") or 999999))

    if len(rows_all) != 16:
        print(f"⚠️ WARNING: listado institucional quedó en {len(rows_all)} grupos (esperado: 16).")
        print("   Sugerencia: descarga otras páginas del listado (grupos_p_=2, 3, ...) y guárdalas en data/raw/grupos_listado/")
        print("   Ej: grupos_institucion_935_p2.html")

    extracted_at = now_iso_utc()

    fieldnames = [
        "orden_scienti",
        "nro_gruplac",
        "cod_grupo",
        "nombre_grupo",
        "lider_nombre",
        "categoria",
        "clasificado_en",
        "lineas_investigacion",
        "source_url_listado",
        "source_url_detalle",
        "extracted_at",
        "pipeline_version",
    ]

    out_rows = []
    for r in rows_all:
        orden = int(r["orden_scienti"])
        nro = (r.get("nro_gruplac") or "").strip()

        detalle_path = find_detalle_file_by_orden(orden)
        lineas = []
        if detalle_path and detalle_path.exists():
            lineas = parse_lineas_investigacion_from_detalle(read_text_any_encoding(detalle_path))

        out_rows.append(
            {
                "orden_scienti": orden,
                "nro_gruplac": nro,
                "cod_grupo": r.get("cod_grupo", "").strip(),
                "nombre_grupo": r.get("nombre_grupo", "").strip(),
                "lider_nombre": r.get("lider_nombre", "").strip(),
                "categoria": r.get("categoria", "").strip(),
                "clasificado_en": r.get("clasificado_en", "").strip(),
                "lineas_investigacion": " | ".join(lineas),
                "source_url_listado": SOURCE_URL_LISTADO,
                "source_url_detalle": (DETALLE_URL_TEMPLATE.format(nro=nro) if nro else ""),
                "extracted_at": extracted_at,
                "pipeline_version": PIPELINE_VERSION,
            }
        )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(out_rows)

    print(f"✅ OK: {OUT_CSV} (rows={len(out_rows)})")


if __name__ == "__main__":
    build_master()