"""
Utilidades para logging estructurado en formato JSON.
"""

import json
from pathlib import Path
from typing import Dict, Any
from datetime import datetime
from loguru import logger


class JSONLogWriter:
    """Escribe logs estructurados en formato JSON."""

    def __init__(self, log_path: Path):
        """
        Inicializa el escritor de logs.
        
        Args:
            log_path: Ruta donde guardar los logs JSON
        """
        self.log_path = Path(log_path)
        self.log_path.mkdir(parents=True, exist_ok=True)

    def write_event(self, event: Dict[str, Any], event_type: str = "info"):
        """
        Escribe un evento como JSON.
        
        Args:
            event: Diccionario con datos del evento
            event_type: Tipo de evento (info, error, warning, etc)
        """
        try:
            log_entry = {
                "timestamp": datetime.now().isoformat(),
                "event_type": event_type,
                **event
            }
            
            log_file = self.log_path / f"{event_type}_events.jsonl"
            
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
        
        except Exception as e:
            logger.error(f"Error escribiendo log JSON: {str(e)}")

    def write_metrics(self, metrics: Dict[str, Any]):
        """
        Escribe métricas de ejecución.
        
        Args:
            metrics: Diccionario con métricas
        """
        self.write_event(metrics, "metrics")

    def write_error_log(self, error_message: str, error_type: str = "", context: Dict = None):
        """
        Escribe un log de error.
        
        Args:
            error_message: Mensaje de error
            error_type: Tipo de error
            context: Contexto adicional
        """
        event = {
            "message": error_message,
            "error_type": error_type,
            **(context or {})
        }
        self.write_event(event, "error")
