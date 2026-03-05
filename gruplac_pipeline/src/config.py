"""
Configuración centralizada del proyecto.
"""

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseSettings


class Settings(BaseSettings):
    """Configuración principal del pipeline."""

    # Rutas
    project_root: Path = Path(__file__).parent.parent.parent
    raw_data_path: Path = project_root / "data" / "raw"
    clean_data_path: Path = project_root / "data" / "clean"
    log_path: Path = project_root / "data" / "clean" / "metadatos"

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"

    # Procesamiento
    batch_size: int = 100
    encoding: str = "utf-8"

    # Validación
    validation_strict_mode: bool = False

    class Config:
        env_file = ".env"
        case_sensitive = False

    def __init__(self, **data):
        super().__init__(**data)
        # Crear directorios si no existen
        self.raw_data_path.mkdir(parents=True, exist_ok=True)
        self.clean_data_path.mkdir(parents=True, exist_ok=True)
        self.log_path.mkdir(parents=True, exist_ok=True)


# Instancia global de configuración
load_dotenv()
settings = Settings()
