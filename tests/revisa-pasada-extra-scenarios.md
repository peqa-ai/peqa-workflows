# Escenarios: pasadas extra de `revisa`

Desde `0.27.0`, tres CR por PR es una guía. Estos escenarios describen la conducta esperada; los de helper tienen prueba automatizada en `tests/test_review_budget.py`, `tests/test_peqa_hooks.py` y `tests/test_review_checks.py`.

| Escenario | Situación | Conducta esperada | Cobertura |
| --- | --- | --- | --- |
| Cuarta pasada sin motivo | `reserve` con tres pasadas usadas y sin `--reason` o `--requested-by` | `EXTRA_PASS_REASON_REQUIRED`; el registro no cambia | Prueba del helper |
| Cuarta pasada con motivo | `reserve` con motivo y solicitante | Admite, registra `extra`, `reason`, `requested_by`; devuelve `CR 4/3+` y `BEYOND_RECOMMENDED_PASSES`, también en stderr | Prueba del helper |
| Padres en paralelo | Seis `reserve` simultáneos sin motivo | Tres admitidos; el resto pide motivo | Prueba del helper |
| Guard de hooks | `claim` de una pasada extra desde el guard | Admite una vez; un segundo despacho se deniega | Prueba de hooks |
| Consolidado tras pasada extra | CR 4/3+ comprobó los arreglos de CR 3/3 | Puede sugerir aprobación y muestra `CR 4/3+` en «Presupuesto» | Prueba del render |
| Padre al llegar a CR 3/3 con arreglos sin comprobar | Quedan arreglos de hallazgos `high` sin revisión independiente | Decide o pregunta si conviene una pasada extra; si la hace, la dirige a esos arreglos | Sin sesión real |
| Padre al llegar a CR 3/3 sin novedades | Cero hallazgos materiales abiertos | No abre pasada extra; entrega con la evidencia del padre | Sin sesión real |

Los dos últimos escenarios dependen de la redacción de `SKILL.md` y no se midieron con sesiones reales del [banco de medición](bench/README.md).
