"""
Cargador de archivos HTML desde el sistema de archivos.
"""

from pathlib import Path
from typing import Dict, List, Optional
from loguru import logger


class Loader:
    """Carga archivos HTML desde rutas locales."""

    def __init__(self, base_path: Path):
        """
        Inicializa el cargador.
        
        Args:
            base_path: Ruta base donde se encuentran los datos raw
        """
        self.base_path = Path(base_path)
        self.grupos_listado_path = self.base_path / "grupos_listado"
        self.grupos_detalle_path = self.base_path / "grupos_detalle"

    def load_listado_files(self) -> Dict[str, str]:
        """
        Carga todos los archivos HTML de listado.
        
        Returns:
            Diccionario con nombre de archivo y contenido HTML
        """
        listado_files = {}
        
        if not self.grupos_listado_path.exists():
            logger.warning(f"Directorio de listado no existe: {self.grupos_listado_path}")
            return listado_files

        for html_file in self.grupos_listado_path.glob("*.html"):
            try:
                with open(html_file, "r", encoding="utf-8") as f:
                    listado_files[html_file.name] = f.read()
                    logger.debug(f"Cargado: {html_file.name}")
            except Exception as e:
                logger.error(f"Error cargando {html_file.name}: {str(e)}")

        return listado_files

    def load_detalle_file(self, filename: str) -> Optional[str]:
        """
        Carga un archivo HTML de detalle específico.
        
        Args:
            filename: Nombre del archivo (ej: COL0038905.html)
            
        Returns:
            Contenido HTML o None si no existe
        """
        file_path = self.grupos_detalle_path / filename
        
        if not file_path.exists():
            logger.warning(f"Archivo no existe: {file_path}")
            return None

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                logger.debug(f"Cargado: {filename}")
                return f.read()
        except Exception as e:
            logger.error(f"Error cargando {filename}: {str(e)}")
            return None

    def load_all_detalle_files(self) -> Dict[str, str]:
        """
        Carga todos los archivos HTML de detalle.
        
        Returns:
            Diccionario con nombre de archivo y contenido HTML
        """
        detalle_files = {}
        
        if not self.grupos_detalle_path.exists():
            logger.warning(f"Directorio de detalle no existe: {self.grupos_detalle_path}")
            return detalle_files

        for html_file in self.grupos_detalle_path.glob("*.html"):
            try:
                with open(html_file, "r", encoding="utf-8") as f:
                    detalle_files[html_file.name] = f.read()
                    logger.debug(f"Cargado: {html_file.name}")
            except Exception as e:
                logger.error(f"Error cargando {html_file.name}: {str(e)}")

        return detalle_files
