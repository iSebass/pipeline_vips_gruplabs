"""
Reglas de validación de datos.
"""

from typing import Dict, List, Any, Tuple
from loguru import logger


class Validator:
    """Aplica reglas de validación a los datos."""

    def __init__(self, strict_mode: bool = False):
        """
        Inicializa el validador.
        
        Args:
            strict_mode: Si True, falla con el primer error
        """
        self.strict_mode = strict_mode
        self.errors: List[str] = []

    def validate_record(self, record: Dict[str, Any], schema: Dict[str, Any] = None) -> Tuple[bool, List[str]]:
        """
        Valida un registro contra reglas.
        
        Args:
            record: Registro a validar
            schema: Schema de validación (opcional)
            
        Returns:
            Tupla (es_válido, lista_de_errores)
        """
        self.errors = []
        
        # Validaciones básicas
        if not isinstance(record, dict):
            self.errors.append("Record debe ser un diccionario")
            return False, self.errors

        # Implementar validaciones específicas
        self._validate_required_fields(record)
        self._validate_field_types(record)

        return len(self.errors) == 0, self.errors

    def _validate_required_fields(self, record: Dict[str, Any]):
        """Valida campos requeridos."""
        required_fields = ["grupo_id", "nombre"]
        
        for field in required_fields:
            if field not in record or not record[field]:
                self.errors.append(f"Campo requerido faltante: {field}")
                if self.strict_mode:
                    raise ValueError(f"Campo requerido faltante: {field}")

    def _validate_field_types(self, record: Dict[str, Any]):
        """Valida tipos de datos."""
        # Implementar validaciones de tipo específicas
        pass

    def get_validation_report(self) -> Dict[str, Any]:
        """
        Retorna reporte de validación.
        
        Returns:
            Diccionario con estadísticas de validación
        """
        return {
            "total_errores": len(self.errors),
            "errores": self.errors
        }
