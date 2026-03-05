"""
Exportación de datos a CSV.
"""

from pathlib import Path
from typing import List, Dict, Any
import csv
from loguru import logger


class CSVExporter:
    """Exporta datos procesados a archivos CSV."""

    def __init__(self, output_path: Path):
        """
        Inicializa el exportador.
        
        Args:
            output_path: Ruta donde guardar los archivos CSV
        """
        self.output_path = Path(output_path)
        self.output_path.mkdir(parents=True, exist_ok=True)

    def export_by_category(self, data: Dict[str, List[Dict[str, Any]]], category_field: str = "categoria"):
        """
        Exporta datos agrupados por categoría.
        
        Args:
            data: Diccionario con datos a exportar
            category_field: Campo que contiene la categoría
        """
        try:
            for categoria, records in data.items():
                self.export_records(
                    records,
                    f"grupos_{categoria}.csv"
                )
                logger.info(f"Exportados {len(records)} grupos de categoría {categoria}")
                
        except Exception as e:
            logger.error(f"Error exportando por categoría: {str(e)}")
            raise

    def export_records(self, records: List[Dict[str, Any]], filename: str):
        """
        Exporta una lista de registros a CSV.
        
        Args:
            records: Lista de diccionarios a exportar
            filename: Nombre del archivo output
        """
        if not records:
            logger.warning(f"No hay registros para exportar a {filename}")
            return

        try:
            file_path = self.output_path / filename
            
            # Obtener fieldnames del primer registro
            fieldnames = records[0].keys()
            
            with open(file_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(records)
            
            logger.info(f"Exportados {len(records)} registros a {filename}")
            
        except Exception as e:
            logger.error(f"Error exportando {filename}: {str(e)}")
            raise
