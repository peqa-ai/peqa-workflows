# Estándares de código: reportes

Stack: Python 3.10+, solo biblioteca estándar, `unittest`. Comprobaciones: `python3 -m unittest discover -s tests`.

## Errores
- Las funciones del paquete `reportes` señalan una entrada inválida con `ReporteError` de `reportes/errores.py`; nunca con `ValueError` ni devolviendo `None`. Así la línea de comandos tiene un solo error que capturar.

## Salida
- Solo `reportes/__main__.py` escribe en la terminal. El resto del paquete usa `logging` con `logging.getLogger(__name__)`.

## Pruebas
- Cada función pública nueva trae una prueba de su caso normal y otra de su caso de error.
