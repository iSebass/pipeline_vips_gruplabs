"""
Normalización de datos extraídos.
"""

from typing import Any, Dict
from datetime import datetime
import re
from loguru import logger


class Normalizer:
    """Normaliza strings, fechas, IDs y otros datos."""

    @staticmethod
    def normalize_string(value: str) -> str:
        """
        Normaliza cadenas de texto.
        
        Args:
            value: Cadena a normalizar
            
        Returns:
            Cadena normalizada
        """
        if not isinstance(value, str):
            return value
        
        # Eliminar espacios múltiples
        value = re.sub(r'\s+', ' ', value)
        # Trim
        value = value.strip()
        
        return value

    @staticmethod
    def normalize_date(value: str, format_in: str = "%d/%m/%Y") -> str:
        """
        Normaliza fechas a formato ISO.
        
        Args:
            value: Fecha como string
            format_in: Formato de entrada
            
        Returns:
            Fecha en formato ISO (YYYY-MM-DD)
        """
        try:
            date_obj = datetime.strptime(value, format_in)
            return date_obj.strftime("%Y-%m-%d")
        except Exception as e:
            logger.warning(f"Error normalizando fecha '{value}': {str(e)}")
            return value

    @staticmethod
    def normalize_id(value: str) -> str:
        """
        Normaliza IDs.
        
        Args:
            value: ID a normalizar
            
        Returns:
            ID normalizado
        """
        if not isinstance(value, str):
            return str(value)
        
        # Convertir a mayúsculas y remover espacios
        value = value.upper().strip()
        
        return value

    def normalize_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normaliza un registro completo.
        
        Args:
            record: Diccionario con datos
            
        Returns:
            Registro normalizado
        """
        normalized = {}
        
        for key, value in record.items():
            if isinstance(value, str):
                normalized[key] = self.normalize_string(value)
            else:
                normalized[key] = value
        
        return normalized
