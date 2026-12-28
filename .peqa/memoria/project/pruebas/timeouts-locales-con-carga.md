---
{
  "schema_version": 1,
  "id": "timeouts-locales-con-carga",
  "title": "Pruebas con tiempo límite fallan en una máquina cargada: compara con una copia intacta de main",
  "category": "pruebas",
  "tags": [
    "ci",
    "git",
    "timeouts"
  ],
  "source": "PR #24 y PR #42 de peqa-ai/peqa-workflows, pruebas locales del 2026-11-14 y del 2026-12-27",
  "scope": "project",
  "machine": null,
  "verification": "observed",
  "environment": "macOS con carga alta de otras aplicaciones; CI de GitHub Actions",
  "recheck": "Si cambian los límites de tiempo o las dependencias de Git",
  "created_at": "2026-11-25T16:31:56.523292Z",
  "updated_at": "2026-12-28T19:44:23.081154Z"
}
---
El 14 de noviembre de 2026, dos pruebas de `tests/test_ui_checks.py` (`TransportTests`) fallaron en local con `TimeoutExpired` en un `git diff` con límite de 20 segundos, en una rama que no tocaba `ui_checks`. La máquina tenía una carga media de entre 9 y 30 por otras aplicaciones. Las mismas pruebas fallaron igual sobre una copia intacta de `main`, y el CI del PR pasó en los tres trabajos.

Cuando falle por tiempo una prueba que tu cambio no toca:

1. Ejecútala sola.
2. Repite la prueba en la revisión base. Para una prueba aislada que solo necesita archivos puede servir `git archive`. Para la suite completa usa un checkout limpio con Git. En el PR #42, dos pruebas de `tests/test_bench.py` fallaron en una copia sin `.git` y pasaron en el checkout. Comprueban el rechazo de una carpeta de salida dentro del repositorio y la exportación desde `HEAD`.
3. Compara el motivo del fallo en ambos entornos. Si se reproduce el mismo timeout en la base, informa la limitación local y contrasta el resultado con el CI. Un fallo por falta de metadatos Git no demuestra una regresión.
