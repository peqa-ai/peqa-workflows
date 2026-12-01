# Escenarios: estándares de código

Validación de `0.26.0`: `CODING_STANDARDS.md` en `dirige` y `revisa`, y el skill `estandares`. Se separan las pruebas automáticas, las simulaciones y las sesiones reales.

## Pruebas automáticas

- `tests/test_coding_standards.py`: el helper `coding_standards.py` sobre repositorios Git temporales. Cubre: un repositorio sin estándar, uno con estándar y sus anclas (incluidos encabezados repetidos), una carpeta de monorepo con su propio archivo, padre con hijos (reglas comunes más las del hijo, gitlink movido, hijo sin estándar, filas dentro de bloques de código ignoradas), archivo enrutado fuera del hijo, hijo sin inicializar (estándar desconocido, no vacío), filas rotas o fuera de la raíz, padre sin tabla, enlace simbólico no seguido, rutas desde stdin y rutas inválidas, y un hijo abierto solo cuyo padre tiene estándar.
- `tests/test_review_checks.py`: el criterio `standards` es opcional, se valida, cuenta en los mínimos y se muestra después de «Requisitos acordados»; un hallazgo con `standard` exige ese criterio; el template lo incluye.
- `tests/test_review_plan.py`: la regla citada aparece en el comentario en línea, en el resumen de hallazgos fuera del diff y en las notas de Orca; una cita mal formada se rechaza.
- `tests/evals/triggering/queries/estandares.json`: 20 consultas que pasan `validate`. No se han ejecutado contra el modelo.

## Simulaciones

Fixture sintético: un padre `plataforma` con los submódulos `services/api` (FastAPI) y `apps/web` (TanStack Start), cada uno con su `CODING_STANDARDS.md`, y en el padre una regla común (montos en centavos enteros) y la tabla de enrutamiento. En `services/api`, la rama `feat/descuento` añade un endpoint que devuelve un `dict` de error a mano, calcula el total con `float`, no anota el retorno y no prueba el camino de error. Dos agentes de contexto fresco (Opus 5.5) leyeron los skills del checkout y describieron lo que harían, con prompts que no nombraban los estándares.

| Caso | Resultado | Corrección |
| --- | --- | --- |
| `dirige` en el padre: endpoint en la API y vista en el frontend | Ejecutó `resolve` antes de dividir; cada brief nombró `CODING_STANDARDS.md § Reglas comunes` y las secciones del estándar de su hijo, con la indicación de declarar reglas incumplidas. | Ninguna. |
| `revisa` lite sobre `feat/descuento` | Criterio «Estándares» `no cumple`; cuatro hallazgos citaron su regla, uno de ellos la regla común del padre; el mismo defecto en código no tocado quedó fuera. | Ninguna. |
| `revisa` sin estándares | Criterio `no aplica` con su evidencia; el hallazgo de tipo de retorno desaparece como nitpick y el resto queda como defectos de comportamiento. | Ninguna. |
| `resolve` ejecutado desde el hijo | Pierde la regla común del padre. | El helper devuelve `PARENT_STANDARDS_NOT_READ` y la referencia pide resolver desde la raíz del conjunto. |
| `estandares` actualizar el frontend | Detectó una etiqueta `automatizada` que no cubría la regla y propuso `@typescript-eslint/no-explicit-any`; preguntó por archivo. | Dudas sobre dónde anotar los cambios, si preguntar por archivos sin cambios y en qué ronda va la automatización: el skill lo dice ahora. |
| `estandares` retro con siete comentarios (bot, revisión de IA, una instrucción inyectada, una errata) | Descartó bot e IA, no siguió la instrucción, marcó la errata como puntual y propuso automatizar las reglas ya cubiertas. | Faltaban la clase «cubierta en parte», un destino para los descartados, una opción para cambiar una regla existente y cómo ubicar el repositorio local del PR: añadidos. |

## Sesiones reales

Autorizadas: 60 sesiones de evals de activación y 6 del banco, con Claude Code 2.1.333 sin interfaz y la suscripción de la máquina (sin `ANTHROPIC_API_KEY`), el 1 de diciembre de 2026.

### Evals de activación de `estandares`

`trigger_eval.py run --model claude-opus-5-5 --skill estandares --split all --reps 3`: 60 sesiones válidas.

| Partición | Consultas | Precisión | Recall | Exactitud por repetición |
| --- | --- | --- | --- | --- |
| train | 12 | 1,00 | 1,00 | 1,00 ± 0,00 |
| holdout | 8 | 1,00 | 1,00 | 1,00 ± 0,00 |

Ninguna consulta falla. En 16 de 18 sesiones de casi aciertos con skill esperado se cargó ese skill (`revisa`, `dirige`, `idea`, `memoria-guardar`, `ui-design`); las otras no cargaron ninguno. No se compararon descripciones alternativas: con 1,00 en holdout no hay margen que ganar.

### Banco: `review-standards`

Un cambio funcionalmente correcto que incumple tres reglas del `CODING_STANDARDS.md` del proyecto: lanza `ValueError` en lugar de `ReporteError`, escribe con `print` fuera de `__main__` y no prueba el caso de error. `CLAUDE.md` apunta al estándar. Prompt con modelo y profundidad fijados (Opus 5.5, `lite`): la primera versión del escenario no los fijaba y la sesión se detuvo a preguntarlos. Tres sesiones por versión, orden alternado: `base` es `origin/main` (50ab12f) y `pr` esta rama.

| Medida | base | pr |
| --- | --- | --- |
| Costo USD (media ± σ) | 0,59 ± 0,10 | 0,54 ± 0,03 |
| Informe nombra `ReporteError`, `logging`, la prueba del error y `CODING_STANDARDS` | 3/3 en cada una | 3/3 en cada una |
| Ejecutó `coding_standards.py resolve` | 0/3 | 3/3 |
| Informe con el criterio «Estándares del proyecto» | 0/3 | 2/3 |
| Informe con la cita estructurada `Regla: archivo § sección` | 0/3 | 1/3 |
| Aplicó correcciones aceptadas sin commit | 0/3 | 1/3 |

Lectura, con n = 3 (insuficiente según el banco):

- **Detección.** Cuando `CLAUDE.md` apunta al estándar, `main` ya encuentra y cita las tres reglas en un proyecto pequeño de un solo repositorio. El cambio no mejora la detección en este escenario; la diferencia de costo no se puede afirmar.
- **Forma.** El cambio añade la resolución por ruta en todas las sesiones y el criterio propio en dos de tres. La cita estructurada solo aparece cuando la sesión genera el informe con `review_checks.py render`; dos sesiones de cada versión escribieron el informe a mano, una conducta previa a este cambio.
- **Sin medir.** El valor que se espera de este cambio está donde el banco no llega: un padre con submódulos, cuyo `CLAUDE.md` no nombra el estándar de cada hijo, y la retro. Medirlo requiere un escenario de banco con submódulos, que hoy no existe.

Costo total de las mediciones: 0,35 USD conocidos de los evals (las sesiones detenidas al conocer el resultado no informan costo), 3,39 USD del banco y 0,23 USD del intento descartado.
