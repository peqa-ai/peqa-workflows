---
{
  "schema_version": 1,
  "id": "consumo-por-entregable",
  "title": "Comparar consumo por entregable sin duplicar llamadas",
  "category": "pruebas",
  "tags": [
    "agentes",
    "caché",
    "medición"
  ],
  "source": "PR #44, references/usage.md y auditoría del 29-12-2026",
  "scope": "project",
  "machine": null,
  "verification": "observed",
  "environment": "Codex y Claude Code",
  "recheck": "Si cambia la contabilidad de los clientes.",
  "created_at": "2026-12-29T19:59:37.899461Z",
  "updated_at": "2026-12-29T19:59:37.899461Z"
}
---
Al comparar periodos, separa entrada nueva, lectura de caché y salida. Comprueba si el host, el agente padre o el proxy ya incluyen las llamadas de los hijos. Cuenta cada llamada una vez. Para tareas comparables, suma los tokens de intentos con resultado conocido, incluidos los que entregaron cero, y divide entre los entregables aceptados. Si falta un denominador fiable, declara la limitación. Contrasta correcciones y regresiones antes de atribuir una mejora a la reducción de contexto. Los bytes de instrucciones no demuestran ahorro de cuota.
