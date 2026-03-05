"""
Tests para el parser de detalles de grupos.
"""

import pytest
from pathlib import Path
from src.extract.grupo_detalle import GrupoDetalleParser


class TestGrupoDetalleParser:
    """Suite de tests para GrupoDetalleParser."""

    @pytest.fixture
    def parser(self):
        """Fixture que retorna una instancia del parser."""
        return GrupoDetalleParser()

    @pytest.fixture
    def sample_html(self):
        """Fixture que retorna HTML de ejemplo."""
        fixture_path = Path(__file__).parent / "fixtures" / "COL0038905.html"
        if fixture_path.exists():
            with open(fixture_path, "r", encoding="utf-8") as f:
                return f.read()
        return "<html></html>"

    def test_parser_inicializa(self, parser):
        """Test que el parser se inicializa correctamente."""
        assert parser is not None
        assert isinstance(parser, GrupoDetalleParser)

    def test_parse_html_valido(self, parser, sample_html):
        """Test parseando HTML válido."""
        result = parser.parse(sample_html)
        assert isinstance(result, dict)
        assert "campos_base" in result
        assert "tablas" in result

    def test_extract_campos_base(self, parser, sample_html):
        """Test extrayendo campos base."""
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(sample_html, "html.parser")
        campos = parser._extract_campos_base(soup)
        assert isinstance(campos, dict)

    def test_extract_tablas(self, parser, sample_html):
        """Test extrayendo tablas."""
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(sample_html, "html.parser")
        tablas = parser._extract_tablas(soup)
        assert isinstance(tablas, dict)

    def test_parse_error_handling(self, parser):
        """Test que maneja errores en parsing."""
        invalid_html = None
        with pytest.raises(Exception):
            parser.parse(invalid_html)
