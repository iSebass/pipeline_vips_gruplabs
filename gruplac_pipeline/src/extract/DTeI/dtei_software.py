# extract-DTeI/dtei_software.py
from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ---------------- CONFIG ----------------
SESION = "Desarrollo Tecnológico e Innovación"

HTML_DIR = Path("data/raw/grupos_detalle")
OUT_DIR = Path("data/clean/DTeI")
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dtei_software.csv"


# -------------- HELPERS ----------------
_BR_RE = re.compile(r"(?i)<br\s*/?>")
_TAG_RE = re.compile(r"<[^>]+>")


def clean_text_preserve_breaks(html: str) -> str:
    """
    Convierte <br> a saltos de línea, luego quita tags y normaliza espacios
    SIN destruir los saltos de línea (clave para parsear bien).
    """
    if html is None:
        return ""
    html = unescape(html)
    html = _BR_RE.sub("\n", html)
    html = _TAG_RE.sub(" ", html)

    # normaliza espacios por línea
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
    """
    Usa el nombre del archivo como 'nombre_grupo' (rápido y estable en tu flujo).
    - Convierte '_' en espacios.
    - Compacta múltiples espacios.
    """
    name = p.stem.replace("_", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name


def find_table_softwares(html: str) -> tuple[str, str] | None:
    """
    Encuentra la tabla cuyo encabezado sea "Software" o "Softwares" (tolerante).
    Retorna (header_text, table_html).
    """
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
        h = norm(header_txt)
        if h in ("software", "softwares"):
            return header_txt, tb
    return None


def con_contrato_from_td1(td1_html: str) -> str:
    if re.search(r"chulo_1\.jpg", td1_html, flags=re.I):
        return "1"
    if re.search(r"chulo_0\.jpg", td1_html, flags=re.I):
        return "0"
    return ""


def parse_item_from_lines(text: str) -> dict:
    """
    text viene multilinea, similar a como se ve en el HTML (por br).
    Esperado (ejemplo):
      1.- Computacional : TITULO
      Colombia, 2021,
      Disponibilidad: Restringido, Sitio web: http://...
      Nombre comercial: X, Nombre del proyecto: Y
      Institución financiadora: Z
      Autores: A, B
    """
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    joined = " ".join(lines)

    # item_num
    item_num = ""
    if lines:
        m = re.match(r"^\s*(\d+)\s*[\.\-]", lines[0])
        if m:
            item_num = m.group(1)

    # tipo y titulo desde primera línea
    tipo = ""
    titulo = ""
    if lines:
        # tolera "1.-" y "1.-"
        m1 = re.match(r"^\s*\d+\s*[\.\-]\s*(.+?)\s*:\s*(.+)\s*$", lines[0])
        if m1:
            tipo = m1.group(1).strip()
            titulo = m1.group(2).strip()
        else:
            parts = lines[0].split(":", 1)
            if len(parts) == 2:
                titulo = parts[1].strip()

    # país y año: normalmente en la segunda línea "Colombia, 2021,"
    pais = ""
    anio = ""
    for ln in lines[1:4]:
        mpy = re.search(
            r"^\s*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ .\-]+)\s*,\s*(\d{4})\s*,?\s*$",
            ln,
        )
        if mpy:
            pais = mpy.group(1).strip()
            anio = mpy.group(2).strip()
            break

    # disponibilidad
    disponibilidad = ""
    mdisp = re.search(r"Disponibilidad:\s*([^,]+)", joined, flags=re.I)
    if mdisp:
        disponibilidad = mdisp.group(1).strip()

    # sitio web: captura hasta coma o salto de línea
    sitio_web = ""
    mweb = re.search(r"Sitio web:\s*([^\n,]+)", text, flags=re.I)
    if mweb:
        sitio_web = mweb.group(1).strip().rstrip(",").strip()

    # nombre comercial
    nombre_comercial = ""
    mnc = re.search(
        r"Nombre comercial:\s*(.*?)(?:,\s*Nombre del proyecto:|Nombre del proyecto:|\n|$)",
        text,
        flags=re.I,
    )
    if mnc:
        nombre_comercial = mnc.group(1).strip().strip(",")

    # nombre del proyecto (a veces vacío)
    nombre_proyecto = ""
    mnp = re.search(
        r"Nombre del proyecto:\s*(.*?)(?:\n|Institución financiadora:|Autores:|$)",
        text,
        flags=re.I,
    )
    if mnp:
        nombre_proyecto = mnp.group(1).strip().strip(",")

    # institución financiadora
    institucion_financiadora = ""
    mif = re.search(
        r"Instituci[oó]n financiadora:\s*(.*?)(?:\n|Autores:|$)",
        text,
        flags=re.I,
    )
    if mif:
        institucion_financiadora = mif.group(1).strip().strip(",")

    # autores
    autores = ""
    maut = re.search(r"Autores:\s*(.*?)(?:\n|$)", text, flags=re.I)
    if maut:
        autores = maut.group(1).strip()

    return {
        "item_num": item_num,
        "tipo": tipo,
        "titulo": titulo,
        "pais": pais,
        "anio": anio,
        "disponibilidad": disponibilidad,
        "sitio_web": sitio_web,
        "nombre_comercial": nombre_comercial,
        "nombre_proyecto": nombre_proyecto,
        "institucion_financiadora": institucion_financiadora,
        "autores": autores,
    }


def extract_rows_from_table(table_html: str) -> list[dict]:
    rows = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)
    for tr in trs:
        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        con_contrato = con_contrato_from_td1(tds[0])
        info_text = clean_text_preserve_breaks(tds[1])

        # filtra ruido: debe iniciar con "N.-"
        if not info_text:
            continue
        first_line = info_text.split("\n", 1)[0]
        if not re.match(r"^\s*\d+\s*[\.\-]", first_line):
            continue

        item = parse_item_from_lines(info_text)
        item["con_contrato"] = con_contrato
        rows.append(item)

    return rows


# ---------------- MAIN ----------------
def main() -> None:
    extracted_at = datetime.now(timezone.utc).isoformat()

    fieldnames = [
        "sesion",
        "nombre_grupo",
        "item_num",
        "tipo",
        "titulo",
        "pais",
        "anio",
        "disponibilidad",
        "sitio_web",
        "nombre_comercial",
        "nombre_proyecto",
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

    out_rows = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        source_url = guess_source_url(html)
        nombre_grupo = nombre_grupo_from_filename(f)

        found = find_table_softwares(html)
        if not found:
            continue

        _, table_html = found
        items = extract_rows_from_table(table_html)

        for it in items:
            out_rows.append(
                {
                    "sesion": SESION,
                    "nombre_grupo": nombre_grupo,
                    "item_num": it.get("item_num", ""),
                    "tipo": it.get("tipo", ""),
                    "titulo": it.get("titulo", ""),
                    "pais": it.get("pais", ""),
                    "anio": it.get("anio", ""),
                    "disponibilidad": it.get("disponibilidad", ""),
                    "sitio_web": it.get("sitio_web", ""),
                    "nombre_comercial": it.get("nombre_comercial", ""),
                    "nombre_proyecto": it.get("nombre_proyecto", ""),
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
        w.writerows(out_rows)

    print(f"✅ Listo: {OUT_CSV} | rows={len(out_rows)}")


if __name__ == "__main__":
    main()