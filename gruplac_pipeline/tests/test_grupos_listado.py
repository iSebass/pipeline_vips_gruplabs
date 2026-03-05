"""
Tests para el parser de listados de grupos.
"""

import pytest
from pathlib import Path
from src.extract.grupos_listado import GruposListadoParser


class TestGruposListadoParser:
    """Suite de tests para GruposListadoParser."""

    @pytest.fixture
    def parser(self):
        """Fixture que retorna una instancia del parser."""
        return GruposListadoParser()

    @pytest.fixture
    def sample_html(self):
        """Fixture que retorna HTML de ejemplo."""
        fixture_path = Path(__file__).parent / "fixtures" / "grupos_institucion_935.html"
        if fixture_path.exists():
            with open(fixture_path, "r", encoding="utf-8") as f:
                return f.read()
        return "<html></html>"

    def test_parser_inicializa(self, parser):
        """Test que el parser se inicializa correctamente."""
        assert parser is not None
        assert isinstance(parser, GruposListadoParser)

    def test_parse_html_valido(self, parser, sample_html):
        """Test parseando HTML válido."""
        result = parser.parse(sample_html)
        assert isinstance(result, dict)

    def test_extract_group_urls(self, parser, sample_html):
        """Test extrayendo URLs de grupos."""
        urls = parser.extract_group_urls(sample_html)
        assert isinstance(urls, list)

    def test_parse_error_handling(self, parser):
        """Test que maneja errores en parsing."""
        invalid_html = None
        # Debería manejar gracefully o lanzar excepción clara
        with pytest.raises(Exception):
            parser.parse(invalid_html)
