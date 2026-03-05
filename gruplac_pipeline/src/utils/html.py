"""
Utilidades para manipulación de HTML con BeautifulSoup.
"""

import re
from typing import List, Optional
from bs4 import BeautifulSoup, NavigableString, Tag


def clean_html_string(text: str) -> str:
    """
    Limpia cadenas extraídas de HTML.
    
    Args:
        text: Texto a limpiar
        
    Returns:
        Texto limpio
    """
    if not text:
        return ""
    
    # Remover espacios en blanco múltiples
    text = re.sub(r'\s+', ' ', text)
    # Trim
    text = text.strip()
    
    return text


def extract_table_data(table: Tag) -> List[dict]:
    """
    Extrae datos de una tabla HTML a lista de diccionarios.
    
    Args:
        table: Elemento <table> de BeautifulSoup
        
    Returns:
        Lista de diccionarios con datos de la tabla
    """
    data = []
    
    # Extraer headers
    headers = []
    header_row = table.find("tr")
    
    if header_row:
        for th in header_row.find_all(["th", "td"]):
            headers.append(clean_html_string(th.get_text()))
    
    # Extraer filas
    rows = table.find_all("tr")[1:]
    
    for row in rows:
        row_data = {}
        cells = row.find_all("td")
        
        for i, cell in enumerate(cells):
            if i < len(headers):
                row_data[headers[i]] = clean_html_string(cell.get_text())
        
        if row_data:
            data.append(row_data)
    
    return data


def extract_text(element: Optional[Tag]) -> str:
    """
    Extrae y limpia texto de un elemento.
    
    Args:
        element: Elemento BeautifulSoup
        
    Returns:
        Texto extraído y limpiado
    """
    if not element:
        return ""
    
    return clean_html_string(element.get_text())


def find_by_label(soup: BeautifulSoup, label: str) -> Optional[str]:
    """
    Encuentra un valor precedido por una etiqueta/label.
    
    Args:
        soup: Objeto BeautifulSoup
        label: Texto de la etiqueta a buscar
        
    Returns:
        Valor encontrado o None
    """
    label_element = soup.find(text=re.compile(label, re.IGNORECASE))
    
    if label_element:
        parent = label_element.parent
        # Buscar en el siguiente elemento hermano
        next_sibling = parent.find_next_sibling()
        if next_sibling:
            return extract_text(next_sibling)
    
    return None
