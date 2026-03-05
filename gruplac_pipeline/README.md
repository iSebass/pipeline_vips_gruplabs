# GRUPLAC Pipeline

Pipeline ETL para la extracción, transformación y validación de datos de grupos de investigación del sistema GRUPLAC.

## Descripción

Este proyecto implementa un pipeline automático para procesar información de grupos académicos/de investigación, incluyendo:

- **Extracción**: Lectura de HTML desde fuentes locales
- **Transformación**: Normalización de datos (strings, fechas, IDs)
- **Validación**: Aplicación de reglas de calidad
- **Publicación**: Exportación a CSV por categoría

## Estructura del Proyecto

```
gruplac_pipeline/
├── data/
│   ├── raw/              # Datos sin procesar (HTML)
│   │   ├── grupos_listado/   # Listados de categorización
│   │   └── grupos_detalle/   # Detalles individuales de grupos
│   └── clean/            # Datos procesados
│       ├── grupos/       # Salidas normalizadas (CSV)
│       └── metadatos/    # Logs y métricas de ejecución
├── src/
│   ├── ingest/           # Carga de datos desde disco
│   ├── extract/          # Parsers HTML
|        ├── dp           # Divulgacion Pub. Cien
|        ├── DTeI         # Desa. Tecn e Inno
|        ├── apsc         # Apro. Soc. Conoc       
│   ├── transform/        # Normalización
│   ├── validate/         # Reglas de validación
│   ├── publish/          # Exportación
│   ├── utils/            # Utilidades reutilizables
│   ├── config.py         # Configuración del proyecto
│   └── run.py            # Orquestación del pipeline
└── tests/                # Suite de pruebas
    └── fixtures/         # Datos de prueba
```

## Requisitos

- Python 3.8+
- Poetry o pip

## Instalación

```bash
# Con Poetry
poetry install

# Con pip
pip install -r requirements.txt
```

## Configuración

1. Copia el archivo `.env.example` a `.env`:
   ```bash
   cp .env.example .env
   ```

2. Configura las variables de entorno según tu ambiente

## Uso

```bash
# Ejecutar el pipeline completo
python -m src.run

# Ejecutar solo etapa de extracción
python -m src.extract.grupos_listado
```

## Testing

```bash
pytest tests/
```

## Contribución

Por favor sigue las convenciones de código del proyecto y añade tests para nuevas funcionalidades.
