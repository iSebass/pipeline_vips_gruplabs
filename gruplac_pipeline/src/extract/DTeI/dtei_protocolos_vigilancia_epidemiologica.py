from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path


# ---------------- CONFIG ----------------
SESION = "Desarrollo Tecnológico e Innovación"
TABLE_TITLE = "Protocolos de vigilancia epidemiológica"
TIPO_DEFAULT = "Protocolo de vigilancia epidemiológica"

HTML_DIR = Path("data/raw/grupos_detalle")

OUT_DIR = Path("data/clean/DTeI")
OUT_DIR.mkdir(parents=True, exist_ok=True)

RAW_DIR = Path("data/raw/debug/DTeI")
RAW_DIR.mkdir(parents=True, exist_ok=True)

OUT_CSV = OUT_DIR / "dtei_protocolos_vigilancia_epidemiologica.csv"
OUT_RAW_CSV = RAW_DIR / "dtei_protocolos_vigilancia_epidemiologica_raw.csv"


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


def extract_raw_items(table_html: str) -> list[dict]:
    """
    Extrae items crudos por <tr>.
    Como no sabemos formato real, solo guarda:
      - item_num si existe (1.- / 1.)
      - raw_text (texto completo limpio)
      - con_contrato
    """
    items = []
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table_html, flags=re.I | re.S)

    for tr in trs:
        # saltar encabezados
        if re.search(r"celdaEncabezado", tr, flags=re.I):
            continue

        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.I | re.S)
        if len(tds) < 2:
            continue

        raw_text = clean_text_preserve_breaks(tds[1])
        if not raw_text:
            continue

        first = raw_text.split("\n", 1)[0]
        mnum = re.match(r"^\s*(\d+)\s*[\.\-]\s*(.*)$", first)
        item_num = mnum.group(1) if mnum else ""

        items.append(
            {
                "item_num": item_num,
                "raw_text": raw_text,
                "con_contrato": con_contrato_from_td1(tds[0]),
            }
        )

    return items


def build_clean_row_from_raw(raw_text: str) -> dict:
    """
    Heurística mínima (no asume estructura):
    - titulo = primera línea sin numeración
    - anio = primer YYYY encontrado
    - resto vacío por ahora
    """
    lines = [ln.strip() for ln in raw_text.split("\n") if ln.strip()]
    first = lines[0] if lines else ""

    # quitar "1.-" o "1."
    first = re.sub(r"^\s*\d+\s*[\.\-]\s*", "", first).strip()

    # año: primer 4 dígitos (1900-2099)
    anio = ""
    my = re.search(r"\b(19\d{2}|20\d{2})\b", raw_text)
    if my:
        anio = my.group(1)

    return {
        "tipo": TIPO_DEFAULT,
        "titulo": first,
        "pais": "",
        "anio": anio,
        "disponibilidad": "",
        "institucion_financiadora": "",
        "autores": "",
    }


# ---------------- MAIN ----------------
def build_csv() -> None:
    extracted_at = datetime.now(timezone.utc).isoformat()

    if not HTML_DIR.exists():
        raise FileNotFoundError(f"No existe: {HTML_DIR.resolve()}")

    html_files = sorted(HTML_DIR.glob("*.html"))
    if not html_files:
        raise FileNotFoundError(f"No hay HTML en: {HTML_DIR.resolve()}")

    # clean
    clean_fieldnames = [
        "sesion",
        "nombre_grupo",
        "item_num",
        "tipo",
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
    clean_rows: list[dict] = []

    # raw debug (1 fila por item crudo; si no hay items, al menos 1 fila por tabla encontrada)
    raw_fieldnames = [
        "nombre_grupo",
        "source_url",
        "table_title",
        "table_found",
        "table_text",
        "item_num",
        "con_contrato",
        "raw_item_text",
        "extracted_at",
    ]
    raw_rows: list[dict] = []

    for f in html_files:
        html = f.read_text(encoding="utf-8", errors="ignore")
        source_url = guess_source_url(html)
        nombre_grupo = nombre_grupo_from_filename(f)

        table_html = find_table_by_exact_header(html, TABLE_TITLE)

        if not table_html:
            # si no está la tabla, NO metemos raw (para no llenar basura)
            continue

        table_text = clean_text_preserve_breaks(table_html)
        items = extract_raw_items(table_html)

        if not items:
            # Tabla existe pero sin items → dejamos evidencia raw
            raw_rows.append(
                {
                    "nombre_grupo": nombre_grupo,
                    "source_url": source_url,
                    "table_title": TABLE_TITLE,
                    "table_found": "1",
                    "table_text": table_text,
                    "item_num": "",
                    "con_contrato": "",
                    "raw_item_text": "",
                    "extracted_at": extracted_at,
                }
            )
            continue

        # Si hay items, guardamos cada item crudo y además intentamos un clean mínimo
        for it in items:
            raw_rows.append(
                {
                    "nombre_grupo": nombre_grupo,
                    "source_url": source_url,
                    "table_title": TABLE_TITLE,
                    "table_found": "1",
                    "table_text": "",  # evitamos repetir el texto gigante por item
                    "item_num": it.get("item_num", ""),
                    "con_contrato": it.get("con_contrato", ""),
                    "raw_item_text": it.get("raw_text", ""),
                    "extracted_at": extracted_at,
                }
            )

            clean_guess = build_clean_row_from_raw(it.get("raw_text", ""))
            clean_rows.append(
                {
                    "sesion": SESION,
                    "nombre_grupo": nombre_grupo,
                    "item_num": it.get("item_num", ""),
                    "tipo": clean_guess.get("tipo", ""),
                    "titulo": clean_guess.get("titulo", ""),
                    "pais": clean_guess.get("pais", ""),
                    "anio": clean_guess.get("anio", ""),
                    "disponibilidad": clean_guess.get("disponibilidad", ""),
                    "institucion_financiadora": clean_guess.get("institucion_financiadora", ""),
                    "autores": clean_guess.get("autores", ""),
                    "con_contrato": it.get("con_contrato", ""),
                    "source_url": source_url,
                    "extracted_at": extracted_at,
                }
            )

    # escribir clean
    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=clean_fieldnames)
        w.writeheader()
        w.writerows(clean_rows)

    # escribir raw
    with OUT_RAW_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=raw_fieldnames)
        w.writeheader()
        w.writerows(raw_rows)

    print(f"✅ CLEAN: {OUT_CSV} | rows={len(clean_rows)}")
    print(f"🧪 RAW  : {OUT_RAW_CSV} | rows={len(raw_rows)}")


if __name__ == "__main__":
    build_csv()