---
{
  "schema_version": 1,
  "id": "tropiezos-helpers-revisa",
  "title": "Tropiezos al ejecutar los helpers de revisa",
  "category": "revisa",
  "tags": [
    "ci",
    "helpers",
    "revisa"
  ],
  "source": "Sesión del PR #40 de peqa-ai/peqa-workflows (2026-12-18)",
  "scope": "project",
  "machine": null,
  "verification": "observed",
  "environment": "macOS",
  "recheck": "Si cambian los helpers de revisa",
  "created_at": "2026-12-18T15:29:23.413663Z",
  "updated_at": "2026-12-18T15:29:46.444305Z"
}
---
- `review_checks.py validate|render --report` rechaza un archivo bajo `/tmp` con `REPORT_UNREADABLE`: en macOS `/tmp` es un enlace simbólico. Usa `/private/tmp/...`.
- `review_budget.py claim` necesita el mismo `--head` que `reserve`; sin él da `RESERVATION_HEAD_MISMATCH`.
- `coding_standards.py resolve` recibe las rutas por stdin: `git diff --name-only -z <base> HEAD | python3 scripts/coding_standards.py --repo . --paths-from - --null resolve`
- El validador no admite «aprobación sugerida» con una prueba que no esté `passed` ni un criterio `not_verified` (`MINIMUMS_CONTRADICTION`, `RECOMMENDATION_CONTRADICTION`). Espera el CI; una simulación va en la evidencia del criterio de pruebas, no como elemento de `tests`.
- Si el job de macOS del CI termina a los 15 minutos sin pasos, no obtuvo runner: `gh run rerun --failed`.
