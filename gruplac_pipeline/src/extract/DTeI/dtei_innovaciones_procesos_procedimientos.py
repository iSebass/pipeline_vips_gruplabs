from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ---------------- CONFIG ----------------
SESION = "Desarrollo Tecnológico e Innovación"
TABLE_TITLE = "Innovaciones en Procesos y Procedimientos"
CATEGORIA_DTEI = "Innovación en Procesos y Procedimientos"

HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/DTeI")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dtei_innovaciones_procesos_procedimientos.csv"


# -------------- HELPERS ----------------
_BR_RE = re.compile(r"(?i)<br\s*/?>")
_TAG_RE = re.compile(r"<[^>]+>")


def clean_text_preserve_breaks(html: str) -> str:
    """Convierte <br> a saltos de línea y limpia tags sin destruir líneas."""
    if html is None:
        return ""
    html = unescape(html)
    html = _BR_RE.sub("\n", html)
    html = _TAG_RE.sub(" ", html)

    lines = []
    for ln in html.split("\n"):
        ln = re.sub(r"\s+", " ", ln).strip()
        if ln:
            lines.append(ln)
    return "\n".join(lines)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def guess_source_url(html: str) -> str:
    m = re.search(r"visualiza/visualizagr\.jsp\?nro=(\d+)", html)
    if m:
        return f"https://scienti.minciencias.gov.co/gruplac/jsp/visualiza/visualizagr.jsp?nro={m.group(1)}"
    return ""


def nombre_grupo_from_filename(p: Path) -> str:
    name = p.stem.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name


def find_table_by_exact_header(html: str, title: str) -> str | None:
    """Retorna el HTML de la tabla cuyo celdaEncabezado coincide con title."""
    tables = re.findall(r"(<table\b[^>]*>.*?</table>)", html, flags=re.I | re.S)
    for tb in tables:
        hdr = re.search(
            r"<td[^>]*class=['\"]celdaEncabezado['\"][^>]*colspan=['\"]2['\"][^>]*>(.*?)</td>",
            tb,
            flags=re.I | re.S,
        )
        if not hdr:
            continue
        header_txt = clean_text_preserve_breaks(hdr.group(1))
        if norm(header_txt) == norm(title):
            return tb
    return None


def con_contrato_from_td1(td1_html: str) -> str:
    if re.search(r"chulo_1\.jpg", td1_html, flags=re.I):
        return "1"
    if re.search(r"chulo_0\.jpg", td1_html, flags=re.I):
        return "0"
    return ""


def parse_item(text: str) -> dict:
    """
    Ejemplo:
      1.- Innovación de proceso o procedimiento : Proyecto Educativo ...
      Colombia, 2024,
      Disponibilidad: No restringido, Institución financiadora: ...
      Autores: ...
    """
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    joined = " ".join(lines)

    item_num = ""
    subtipo = ""
    titulo = ""

    if lines:
        # item_num
        mnum = re.match(r"^\s*(\d+)\s*[\.\-]", lines[0])
        if mnum:
            item_num = mnum.group(1)

        # subtipo + titulo
        m1 = re.match(r"^\s*\d+\s*[\.\-]\s*(.+?)\s*:\s*(.+)\s*$", lines[0])
        if m1:
            subtipo = m1.group(1).strip()
            titulo = m1.group(2).strip()
        else:
            # fallback: intenta split por ':'
            parts = lines[0].split(":", 1)
            if len(parts) == 2:
                titulo = parts[1].strip()

    # país y año
    pais = ""
    anio = ""
    for ln in lines[1:4]:
        mpy = re.search(r"^\s*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ .\-]+)\s*,\s*(\d{4})\s*,?\s*$", ln)
        if mpy:
            pais = mpy.group(1).strip()
            anio = mpy.group(2).strip()
            break

    # disponibilidad
    disponibilidad = ""
    mdisp = re.search(r"Disponibilidad:\s*([^,]+)", joined, flags=re.I)
    if mdisp:
        disponibilidad = mdisp.group(1).strip()

    # institución financiadora
    institucion_financiadora = ""
    mif = re.search(r"Instituci[oó]n financiadora:\s*(.*?)(?:\n|Autores:|$)", text, flags=re.I)
    if mif:
        institucion_financiadora = mif.group(1).strip().strip(",")

    # autores
    autores = ""
    maut = re.search(r"Autores:\s*(.*?)(?:\n|$)", text, flags=re.I)
    if maut:
        autores = maut.group(1).strip()

    return {
        "item_num": item_num,
        "subtipo_innovacion": subtipo,
        "titulo": titulo,
        "pais": pais,
        "anio": anio,
        "disponibilidad": disponibilidad,
        "institucion_financiadora": institucion_financiadora,
        "autores": autores,
    }


def extract_items_from_table(table_html: str) -> list[dict]:
    items = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)

    for tr in trs:
        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        raw = clean_text_preserve_breaks(tds[1])
        if not raw:
            continue

        first = raw.split("\n", 1)[0]
        if not re.match(r"^\s*\d+\s*[\.\-]", first):
            continue

        it = parse_item(raw)
        it["con_contrato"] = con_contrato_from_td1(tds[0])
        items.append(it)

    return items


# ---------------- MAIN ----------------
def build_csv() -> None:
    extracted_at = datetime.now(timezone.utc).isoformat()

    fieldnames = [
        "sesion",
        "nombre_grupo",
        "categoria_dtei",
        "subtipo_innovacion",
        "item_num",
        "titulo",
        "pais",
        "anio",
        "disponibilidad",
        "institucion_financiadora",
        "autores",
        "con_contrato",
        "source_url",
        "extracted_at",
    ]

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay HTML en: {HTML_DIR.resolve()}")

    rows = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        source_url = guess_source_url(html)
        nombre_grupo = nombre_grupo_from_filename(f)

        table_html = find_table_by_exact_header(html, TABLE_TITLE)
        if not table_html:
            continue

        items = extract_items_from_table(table_html)
        for it in items:
            rows.append(
                {
                    "sesion": SESION,
                    "nombre_grupo": nombre_grupo,
                    "categoria_dtei": CATEGORIA_DTEI,
                    "subtipo_innovacion": it.get("subtipo_innovacion", ""),
                    "item_num": it.get("item_num", ""),
                    "titulo": it.get("titulo", ""),
                    "pais": it.get("pais", ""),
                    "anio": it.get("anio", ""),
                    "disponibilidad": it.get("disponibilidad", ""),
                    "institucion_financiadora": it.get("institucion_financiadora", ""),
                    "autores": it.get("autores", ""),
                    "con_contrato": it.get("con_contrato", ""),
                    "source_url": source_url,
                    "extracted_at": extracted_at,
                }
            )

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print(f"✅ Listo: {OUT_CSV} | rows={len(rows)}")


if __name__ == "__main__":
    build_csv()