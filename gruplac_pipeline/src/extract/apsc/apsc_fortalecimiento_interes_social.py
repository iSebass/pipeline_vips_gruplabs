# src/extract/apsc_fortalecimiento_interes_social.py
# -*- coding: utf-8 -*-

import csv
import html
import re
from pathlib import Path
from datetime import datetime, timezone
from bs4 import BeautifulSoup


# =========================
# Paths
# =========================
DETALLE_DIR = Path("data/raw/grupos_detalle")
MASTER_CSV = Path("data/clean/grupos/grupos_master.csv")

OUT_DIR = Path("data/clean/apsc")
OUT_CSV = OUT_DIR / "apsc_fortalecimiento_interes_social.csv"

URL_TEMPLATE = "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={nro}"


# =========================
# Header definitivo
# =========================
FIELDNAMES = [
    "seccion",
    "nombre_grupo",
    "item_num",
    "nombre_proyecto",
    "nombre_proceso",
    "anio",
    "medio_verificacion",
    "licencia",
    "source_url",
    "extracted_at",
]


# =========================
# Helpers
# =========================
def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def clean_one_line(s: str) -> str:
    """Normaliza espacios a una sola línea (sin saltos)."""
    s = (s or "").replace("\xa0", " ")
    s = re.sub(r"[ \t\r\f\v]+", " ", s).strip()
    return s


def read_html(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_orden(filename: str):
    m = re.match(r"^(\d{2})", filename)
    return int(m.group(1)) if m else None


def load_master():
    """
    Retorna:
    orden -> (nombre_grupo, nro_gruplac)
    """
    if not MASTER_CSV.exists():
        return {}

    out = {}
    with MASTER_CSV.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                orden = int((row.get("orden_scienti") or "").strip())
            except:
                continue

            out[orden] = (
                (row.get("nombre_grupo") or "").strip(),
                (row.get("nro_gruplac") or "").strip(),
            )
    return out


# =========================
# Extraction
# =========================
def extract_from_html(html_text: str):
    soup = BeautifulSoup(html_text, "html.parser")

    table = None
    seccion = ""

    # Detectar la tabla por el encabezado (td.celdaEncabezado)
    for td in soup.find_all("td", class_=re.compile("celdaEncabezado", re.I)):
        txt = clean_one_line(html.unescape(td.get_text(" ", strip=True)))
        if "Procesos de apropiación social del Conocimiento" in txt:
            table = td.find_parent("table")
            seccion = txt
            break

    if not table:
        return []

    rows = []

    for tr in table.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) != 2:
            continue

        # IMPORTANTÍSIMO:
        # - Mantener saltos de línea para evitar mezclar campos (url + licencia).
        raw0 = html.unescape(tds[1].get_text("\n", strip=True))
        raw0 = raw0.replace("\xa0", " ")

        # item + proceso
        m_proc = re.search(
            r"(\d+)\.\s*Nombre del proceso:\s*(.+?)(?:\n\s*Fecha de presentación:|Fecha de presentación:|$)",
            raw0,
            re.I | re.S,
        )
        if not m_proc:
            continue

        item_num = m_proc.group(1).strip()
        nombre_proceso = clean_one_line(m_proc.group(2))

        # Año
        m_anio = re.search(r"Año:\s*(\d{4})", raw0, re.I)
        anio = m_anio.group(1).strip() if m_anio else ""

        # Medio de verificación: capturar SOLO el URL (hasta primer espacio/coma/salto)
        # Esto evita que se vaya con "Licencia ..."
        m_medio = re.search(
            r"medio de verificación:\s*([^\s,\n]+)",
            raw0,
            re.I,
        )
        medio = m_medio.group(1).strip() if m_medio else ""

        # Licencia: capturar lo que sigue de "del contenido:" hasta antes de "Tipo de formato:"
        m_lic = re.search(
            r"Licencia.*?del contenido:\s*(.+?)(?:\n|,)?\s*Tipo de formato:",
            raw0,
            re.I | re.S,
        )
        licencia = clean_one_line(m_lic.group(1)) if m_lic else ""

        # Proyecto
        m_proj = re.search(r"Nombre del proyecto:\s*(.+)$", raw0, re.I)
        nombre_proyecto = clean_one_line(m_proj.group(1)) if m_proj else ""

        rows.append(
            {
                "seccion": seccion,
                "item_num": item_num,
                "nombre_proyecto": nombre_proyecto,
                "nombre_proceso": nombre_proceso,
                "anio": anio,
                "medio_verificacion": medio,
                "licencia": licencia,
            }
        )

    return rows


# =========================
# Main
# =========================
def build_csv():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    master = load_master()
    html_files = sorted(DETALLE_DIR.glob("*.html"))

    total = 0

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()

        for fp in html_files:
            orden = parse_orden(fp.name)
            if not orden or orden not in master:
                continue

            nombre_grupo, nro = master[orden]
            source_url = URL_TEMPLATE.format(nro=nro)

            html_text = read_html(fp)
            rows = extract_from_html(html_text)

            for r in rows:
                writer.writerow(
                    {
                        "seccion": r["seccion"],
                        "nombre_grupo": nombre_grupo,
                        "item_num": r["item_num"],
                        "nombre_proyecto": r["nombre_proyecto"],
                        "nombre_proceso": r["nombre_proceso"],
                        "anio": r["anio"],
                        "medio_verificacion": r["medio_verificacion"],
                        "licencia": r["licencia"],
                        "source_url": source_url,
                        "extracted_at": now_iso(),
                    }
                )
                total += 1

    print("✅ OK - apsc_fortalecimiento_interes_social generado")
    print(f"   Archivo: {OUT_CSV}")
    print(f"   Filas totales: {total}")


if __name__ == "__main__":
    build_csv()