"""
Utilidades para generación de IDs determinísticos.
"""

import hashlib
from typing import Dict, Any, List


def generate_deterministic_id(data: Dict[str, Any], fields: List[str]) -> str:
    """
    Genera un ID determinístico basado en ciertos campos.
    
    Args:
        data: Diccionario con datos
        fields: Lista de campos a usar para generar el ID
        
    Returns:
        ID determinístico en formato hexadecimal
    """
    # Combinar valores de campos especificados
    combined = "|".join(str(data.get(field, "")) for field in fields)
    
    # Generar hash SHA256
    hash_obj = hashlib.sha256(combined.encode())
    
    return hash_obj.hexdigest()


def generate_short_id(data: Dict[str, Any], fields: List[str], length: int = 8) -> str:
    """
    Genera un ID determinístico acortado.
    
    Args:
        data: Diccionario con datos
        fields: Lista de campos a usar
        length: Longitud del ID resultante
        
    Returns:
        ID determinístico acortado
    """
    id_full = generate_deterministic_id(data, fields)
    return id_full[:length]


def is_deterministic_duplicate(data1: Dict[str, Any], data2: Dict[str, Any], 
                               fields: List[str]) -> bool:
    """
    Verifica si dos registros son duplicados según campos clave.
    
    Args:
        data1: Primer registro
        data2: Segundo registro
        fields: Campos a considerar
        
    Returns:
        True si son duplicados determinísticos
    """
    id1 = generate_deterministic_id(data1, fields)
    id2 = generate_deterministic_id(data2, fields)
    
    return id1 == id2
