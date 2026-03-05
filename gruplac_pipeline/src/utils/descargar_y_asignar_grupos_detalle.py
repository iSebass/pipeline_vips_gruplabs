from __future__ import annotations

import csv
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple, List, Dict
from urllib.parse import urlparse, parse_qs

import requests
from bs4 import BeautifulSoup


# =========================
# CONFIG
# =========================
DETALLE_DIR = Path("data/raw/grupos_detalle")
BACKUP_DIR = Path("data/raw/grupos_detalle/_by_nro_backup")
REPORT_PATH = Path("data/clean/metadatos/asignacion_grupos_detalle.csv")

USER_AGENT = "gruplac-pipeline/1.0 (contact: VIPS-UCEVA; purpose: public-data-extraction)"
TIMEOUT_S = 30
SLEEP_BETWEEN_REQ_S = 1.2   # no intrusivo ✅
MAX_RETRIES = 4


# =========================
# HELPERS
# =========================
def ensure_dirs():
    DETALLE_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)


def slugify(text: str) -> str:
    """Convierte a un slug comparable con tus filenames."""
    t = (text or "").strip()
    t = unicodedata.normalize("NFKD", t)
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = t.upper()
    # reemplazar cualquier cosa no alfanum por _
    t = re.sub(r"[^A-Z0-9]+", "_", t)
    t = re.sub(r"_+", "_", t).strip("_")
    return t


def strip_prefix_numbers(filename_stem: str) -> str:
    """
    Quita prefijos tipo '01', '01_', '01NOMBRE', etc.
    Ej: '01DERECHO_CULTURA' -> 'DERECHO_CULTURA'
        '02_ENERGIAS' -> 'ENERGIAS'
    """
    s = filename_stem
    s = re.sub(r"^\d{1,3}[_\-]?", "", s)     # 01_ / 01- / 01
    return s


def parse_nro_from_url(url: str) -> str:
    q = parse_qs(urlparse(url).query)
    nro = (q.get("nro") or [""])[0]
    return nro


def fetch_html(url: str, session: requests.Session) -> Tuple[str, Optional[str]]:
    """
    Descarga HTML con retries y backoff.
    Retorna (html, error_msg)
    """
    headers = {"User-Agent": USER_AGENT}
    last_err = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = session.get(url, headers=headers, timeout=TIMEOUT_S)
            if resp.status_code >= 400:
                last_err = f"HTTP {resp.status_code}"
            else:
                # Mantener encoding que infiera requests; si hay problemas, forzamos a 'latin-1' o 'utf-8'
                resp.encoding = resp.encoding or "utf-8"
                return resp.text, None
        except Exception as e:
            last_err = str(e)

        # backoff exponencial suave
        sleep_s = (2 ** (attempt - 1)) * 0.8
        time.sleep(sleep_s)

    return "", last_err


def extract_group_name_from_html(html: str) -> Optional[str]:
    """
    Extrae el nombre del grupo desde el HTML de visualizagr.jsp.
    Esto puede variar, así que usamos estrategias robustas.
    """
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ", strip=True)

    # Estrategia 1: buscar patrón "Nombre del grupo" cerca
    # (si el HTML trae etiquetas o labels)
    # Ej: "Nombre del grupo: DERECHO, CULTURA Y SOCIEDAD"
    m = re.search(r"Nombre\s+del\s+grupo\s*[:\-]\s*([A-ZÁÉÍÓÚÜÑ0-9 ,\.\-\(\)]+)", text, re.IGNORECASE)
    if m:
        return m.group(1).strip()

    # Estrategia 2: algunas páginas ponen el nombre como un encabezado grande
    # Tomar el primer h1/h2 fuerte si existe
    for tag in soup.select("h1, h2, h3"):
        candidate = tag.get_text(" ", strip=True)
        if candidate and len(candidate) > 3:
            # filtro básico para evitar textos genéricos
            if "GRUPLAC" not in candidate.upper() and "SCIENTI" not in candidate.upper():
                return candidate.strip()

    # Estrategia 3: fallback: buscar línea que contenga "Grupo de Investigación"
    m2 = re.search(r"(GRUPO\s+DE\s+INVESTIGACI[ÓO]N[^|]{3,120})", text, re.IGNORECASE)
    if m2:
        return m2.group(1).strip()

    return None


def best_match_filename(group_name: str, file_index: Dict[str, Path]) -> Tuple[Optional[Path], str, str]:
    """
    Retorna (path_match, method, warning)
    - Match exacto por slug
    - Si no, intenta match por contención
    - Si no, difflib por similitud
    """
    import difflib

    key = slugify(group_name)

    # 1) exact
    if key in file_index:
        return file_index[key], "exact_slug", ""

    # 2) contención
    for k, p in file_index.items():
        if key in k or k in key:
            return p, "contains_slug", f"Match por contención: '{key}' ~ '{k}'"

    # 3) similitud
    keys = list(file_index.keys())
    best = difflib.get_close_matches(key, keys, n=1, cutoff=0.72)
    if best:
        k = best[0]
        return file_index[k], "similarity", f"Match por similitud: '{key}' ~ '{k}'"

    return None, "not_found", f"No se encontró match para '{group_name}' (slug={key})"


def build_file_index(detalle_dir: Path) -> Dict[str, Path]:
    """
    Indexa archivos existentes por slug del nombre (sin prefijo numérico).
    Ej: '01DERECHO_CULTURA_Y_SOCIEDAD.html' -> key 'DERECHO_CULTURA_Y_SOCIEDAD'
    """
    idx: Dict[str, Path] = {}
    for p in sorted(detalle_dir.glob("*.html")):
        stem = strip_prefix_numbers(p.stem)
        key = slugify(stem)
        idx[key] = p
    return idx

def parse_prefix_num(path: Path) -> int:
    m = re.match(r"^(\d{1,3})", path.stem)
    return int(m.group(1)) if m else 9999

def list_placeholders_by_index(detalle_dir: Path) -> List[Path]:
    files = sorted(detalle_dir.glob("*.html"), key=parse_prefix_num)
    return files


# =========================
# MAIN
# =========================
URLS = [
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000002167",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000002096",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000018199",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000009478",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000002166",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000012207",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000018456",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000019241",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000001967",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000018842",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000015786",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000001999",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000010448",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000020155",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000015636",
    "https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro=00000000000199",
]


def run():
    ensure_dirs()

    file_index = build_file_index(DETALLE_DIR)
    if not file_index:
        raise RuntimeError(f"No encontré archivos .html en {DETALLE_DIR}. Crea primero los placeholders.")
    
    placeholders = list_placeholders_by_index(DETALLE_DIR)

    # Esperamos 16 placeholders
    if len(placeholders) < len(URLS):
        raise RuntimeError(
            f"Faltan placeholders: encontré {len(placeholders)} html en {DETALLE_DIR} "
            f"pero necesito {len(URLS)} para asignar por índice."
        )
    
    

    report_rows: List[dict] = []

    with requests.Session() as session:
        for i, url in enumerate(URLS, start=1):
            nro = parse_nro_from_url(url)
            print(f"[{i:02d}/{len(URLS)}] Descargando nro={nro} ...")

            html, err = fetch_html(url, session=session)
            time.sleep(SLEEP_BETWEEN_REQ_S)

            if err:
                report_rows.append({
                    "index": i,
                    "nro": nro,
                    "url": url,
                    "group_name": "",
                    "old_filename": "",
                    "assigned_filename": "",
                    "match_method": "download_failed",
                    "status": "FAILED",
                    "warning": err
                })
                print(f"  ❌ Error: {err}")
                continue

            # Backup por nro para auditoría
            backup_path = BACKUP_DIR / f"{nro}.html"
            backup_path.write_text(html, encoding="utf-8", errors="replace")

            group_name = extract_group_name_from_html(html) or ""
            if not group_name:
                report_rows.append({
                    "index": i,
                    "nro": nro,
                    "url": url,
                    "group_name": "",
                    "old_filename": "",
                    "assigned_filename": "",
                    "match_method": "no_group_name",
                    "status": "WARNING",
                    "warning": "No pude extraer el nombre del grupo del HTML. Revisar selector/estructura."
                })
                print("  ⚠️ No pude extraer group_name del HTML (revisar).")
                continue

            # ✅ Asignación determinística por índice (orden de URLs = orden Scienti)
            match_path = placeholders[i - 1]
            method = "by_index"
            warn = ""

            old_name = match_path.name
            match_path.write_text(html, encoding="utf-8", errors="replace")

            report_rows.append({
                "index": i,
                "nro": nro,
                "url": url,
                "group_name": group_name,
                "old_filename": old_name,
                "assigned_filename": match_path.name,
                "match_method": method,
                "status": "OK",
                "warning": warn
            })

            print(f"  ✅ Asignado a: {match_path.name}  (method={method})")

            old_name = match_path.name
            # Sobrescribe el archivo correcto con el HTML descargado
            match_path.write_text(html, encoding="utf-8", errors="replace")

            report_rows.append({
                "index": i,
                "nro": nro,
                "url": url,
                "group_name": group_name,
                "old_filename": old_name,
                "assigned_filename": match_path.name,
                "match_method": method,
                "status": "OK",
                "warning": warn
            })

            print(f"  ✅ Asignado a: {match_path.name}  (method={method})")
            if warn:
                print(f"     ℹ️ {warn}")

    # Escribir reporte CSV
    with REPORT_PATH.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=[
            "index", "nro", "url", "group_name",
            "old_filename", "assigned_filename",
            "match_method", "status", "warning"
        ])
        w.writeheader()
        w.writerows(report_rows)

    ok = sum(1 for r in report_rows if r["status"] == "OK")
    warn = sum(1 for r in report_rows if r["status"] == "WARNING")
    fail = sum(1 for r in report_rows if r["status"] == "FAILED")

    print("\nResumen:")
    print(f"  OK: {ok} | WARNING: {warn} | FAILED: {fail}")
    print(f"  Reporte: {REPORT_PATH}")
    print(f"  Backups: {BACKUP_DIR}")


if __name__ == "__main__":
    run()