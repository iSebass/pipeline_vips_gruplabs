"""
Orquestación principal del pipeline ETL.
"""

import sys
from loguru import logger

from src.config import settings
from src.ingest.loader import Loader
from src.extract.grupos_listado import GruposListadoParser
from src.extract.grupo_detalle import GrupoDetalleParser
from src.transform.normalize import Normalizer
from src.validate.rules import Validator
from src.publish.export_csv import CSVExporter


def configure_logger():
    """Configura el logging del pipeline."""
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format="<level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>"
    )
    logger.add(
        settings.log_path / "pipeline.log",
        rotation="500 MB",
        level=settings.log_level,
        format="{time} | {level: <8} | {name}:{function} - {message}"
    )


def run_pipeline():
    """Ejecuta el pipeline completo."""
    configure_logger()
    logger.info("Iniciando pipeline GRUPLAC")

    try:
        # 1. Ingesta
        logger.info("Etapa 1: Ingesta de datos")
        loader = Loader(settings.raw_data_path)

        # 2. Extracción
        logger.info("Etapa 2: Extracción")
        listado_parser = GruposListadoParser()
        detalle_parser = GrupoDetalleParser()

        # 3. Transformación
        logger.info("Etapa 3: Transformación")
        normalizer = Normalizer()

        # 4. Validación
        logger.info("Etapa 4: Validación")
        validator = Validator()

        # 5. Publicación
        logger.info("Etapa 5: Publicación")
        exporter = CSVExporter(settings.clean_data_path)

        logger.info("Pipeline completado exitosamente")

    except Exception as e:
        logger.error(f"Error en pipeline: {str(e)}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    run_pipeline()
