---
{
  "schema_version": 1,
  "id": "memoria-ruta-y-tema",
  "title": "Probar la selección de memoria con ruta sola y con tema",
  "category": "pruebas",
  "tags": [
    "memoria",
    "regresiones",
    "relevancia"
  ],
  "source": "PR #44 y prueba local del 29-12-2026 con 81 notas",
  "scope": "project",
  "machine": null,
  "verification": "observed",
  "environment": "Selector de v0.32.0",
  "recheck": "Al cambiar la priorización o la paginación.",
  "created_at": "2026-12-29T19:59:38.211152Z",
  "updated_at": "2026-12-29T19:59:38.211152Z"
}
---
En una muestra de cinco consultas, una nota relevante pasó del puesto 13 al 1 al buscar por una ruta específica. Otra pasó del 1 al 17 al usar solo la carpeta general de un módulo. Con ruta y tema, las cinco notas esperadas quedaron primeras en ambas versiones. Para evaluar cambios del selector, conserva casos específicos y ambiguos, comprueba la primera página y registra también los retrocesos. La muestra fue manual y no demuestra una mejora general.
