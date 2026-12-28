---
{
  "schema_version": 1,
  "id": "actualizar-plugin-instalado",
  "title": "Los cambios del repositorio no llegan al plugin instalado hasta actualizarlo",
  "category": "distribucion",
  "tags": [
    "instalacion",
    "plugin"
  ],
  "source": "Sesión del 2026-10-30 con Claude Code y verificación del PR #42 y del release v0.30.0 de peqa-ai/peqa-workflows el 2026-12-28",
  "scope": "project",
  "machine": null,
  "verification": "observed",
  "environment": "Claude Code y Codex con el catálogo peqa",
  "recheck": "Si cambia el origen del catálogo o los comandos de los clientes",
  "created_at": "2026-10-30T18:24:47.593219Z",
  "updated_at": "2026-12-28T19:44:22.948731Z"
}
---
Claude Code carga los skills desde la copia instalada del marketplace `peqa`, no desde el checkout. Después de mezclar 0.11.0 en `main`, `claude plugin list` seguía mostrando `peqa-workflows@peqa` 0.10.0, y la sesión usaba esa versión.

Comprueba el origen de `peqa` con `claude plugin marketplace list` y `codex plugin marketplace list`. Si el catálogo local sigue releases estables, mezclar el PR y subir la versión en los manifiestos no actualiza el catálogo. En v0.30.0 se publicó el release en el commit integrado y el actualizador renovó el catálogo antes de ejecutar `claude plugin update peqa-workflows@peqa --scope user` y `codex plugin add peqa-workflows@peqa`.

Comprueba versión y activación con `claude plugin list --json` y `codex plugin list --marketplace peqa --json`. Compara los archivos instalados con los de la etiqueta. Para probar una rama en Claude Code sin instalarla, usa `claude --plugin-dir <checkout>`.

Al simular conducta, apunta a los agentes al `SKILL.md` del checkout modificado, no al skill cargado en la sesión.
