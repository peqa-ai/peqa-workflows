---
name: revisa
description: Use when independent code review is requested, dirige reaches a review gate, or fixes on an existing PR need adversarial rechecking within its remaining review budget.
---

# PEQA revisa

Revisión adversarial por defecto: un revisor independiente intenta refutar que el cambio cumple su objetivo. El padre contrasta sus afirmaciones, decide qué corregir y publica o conserva el resultado.

Antes de reservar la primera pasada de un PR, fija **modelo revisor** y **profundidad** (`lite` o `deep`) con [modelos y profundidad](references/reviewers.md): pregunta en una sola ronda lo que el pedido no diga, con la recomendación primero. Las pasadas posteriores del mismo PR reutilizan esa elección. Si nadie puede responder, aplica la recomendación y declárala en el informe.

Tres CR por PR es la guía recomendada, no un tope. Cuenta la primera revisión y las comprobaciones posteriores, entre todos los agentes, pushes, fallbacks y reanudaciones. Una ejecución iniciada consume una pasada aunque falle o se cancele. Una capacidad descartada antes de iniciar no la consume. Los revisores no crean otros revisores.

Completa la comprobación de capacidades antes de reservar: la reserva marca el inicio del intento y su consumo se conserva aunque falle la admisión o se cancele el envío.

Consulta el estado del [registro opcional de uso](../../references/usage.md) sin activarlo. Si el usuario ya lo habilitó y el entorno permite escribir, registra esta invocación con su ID y resultado.

## Contrato, profundidad y presupuesto

El padre fija objetivo original, alcance, base, revisión exacta, requisitos, profundidad (`lite` o `deep`) y resultados de checks. Identifica el PR por su URL completa: host, repositorio destino y número; un número solo no basta entre forks. Si el usuario invoca `revisa <URL-del-PR>`, inspecciona ese PR y sigue el flujo de [revisión directa por URL de PR](references/report.md#revisión-directa-por-url-de-pr).

Consulta el registro del PR o del cambio previo a su creación, reserva una pasada registrando `--depth lite|deep` y el modelo solicitado, y admite su despacho una única vez con `claim`, según el [controlador de presupuesto](references/budget.md), que comparte estado entre worktrees locales. Conserva el registro en los handoffs. Un historial desconocido no equivale a cero.

- **`lite`**: valida requisitos funcionales, defectos materiales, regresiones, casos borde y cobertura de pruebas. Omite la auditoría completa OWASP Top 10 / NIST SSDF salvo que aparezca un defecto de seguridad obvio, que sí bloquea aprobación. Recomendada para cambios pequeños, de bajo riesgo y directos.
- **`deep`**: revisión adversarial completa. Incluye todo lo de `lite` más [seguridad aplicable al cambio](references/security.md) (OWASP Top 10 y NIST SSDF contrastados en fuentes oficiales, autenticación, autorización y aislamiento de tenants, concurrencia y condiciones de carrera, integridad de datos, secretos y dependencias) y análisis completo de impacto. Recomendada para backend, autenticación, dinero o contabilidad, migraciones, cambios multirrepositorio o alto riesgo.

Toda revisión (`lite` y `deep`) tiene dos ejes: **spec**, si el cambio construyó lo pedido, ni más ni menos, y **estándares**, si cumple los `CODING_STANDARDS.md` que rigen sus rutas. Aplica [revisar contra estándares](../../references/coding-standards.md#revisar-contra-estándares): sin estándares, la revisión es la de siempre y el informe lo dice.

En toda revisión (`lite` y `deep`), aplica también [pruebas y blast radius](references/validation.md): descubre los tests disponibles, haz que el padre ejecute los pertinentes y evalúa consumidores, datos e integración afectados. Si hay submódulos, carga [revisión del conjunto](../../references/submodules.md#revisar-el-conjunto); el diff del padre no sustituye los diffs y la evidencia de sus hijos.

Al llegar a tres pasadas, el padre decide si conviene una pasada extra según lo que dejó la última: arreglos de hallazgos materiales sin comprobar, cambios de comportamiento posteriores o hallazgos nuevos `high` o `critical`. Si el encargo no lo resuelve y hay quien responda, pregunta con la recomendación primero. La pasada extra se reserva con motivo y solicitante, queda registrada como `CR 4/3+` y se dirige a esos arreglos y hallazgos. Sin pasada extra, el padre verifica los cambios, ejecuta los checks pertinentes e informa qué evidencia cubre el estado final y qué quedó sin revisión independiente. Llegar a la guía no es aprobación.

Si el proyecto exige su propia revisión, [contrasta su cobertura](../../references/efficient-execution.md#cuando-el-proyecto-tiene-su-propio-control-de-revisión). Respeta su política de publicación y conserva el consolidado local cuando prohíba comentarios adicionales.

## Una pasada

1. Lanza al revisor con el modelo, el esfuerzo y la profundidad fijados, por la ruta de [modelos y runtime](references/reviewers.md). Si esa ruta falla antes de iniciar, el fallback autorizado es un subagente independiente del motor actual. Todo cambio de modelo o de esfuerzo se declara, con lo solicitado y lo efectivo. Un intento iniciado que falla seguido de otro revisor son dos ejecuciones del presupuesto.
2. Da al revisor un contexto fresco con fuentes originales, requisitos, profundidad (`lite` o `deep`), diff/base/head, archivos nuevos, mapa de repositorios, mapa de `blast_radius.py`, salida de `coding_standards.py resolve` sobre los archivos cambiados y pruebas observadas o pendientes ligadas a esa revisión. Si la base tiene un `REVIEW.md` en la raíz del repositorio, entrégalo también, leído de la base y no del head: dice qué significa fallar en ese repositorio y qué se omite, y un PR no cambia sus propias reglas. Mantén sus primeras conclusiones independientes de la defensa del autor. Su encargo es solo lectura: descubre pruebas, analiza el impacto y solicita al padre las ejecuciones que falten; no edita, publica comentarios, crea revisiones en GitHub, empuja cambios ni delega.
3. En `lite` y `deep`, entrega al revisor la [prohibición de añadir comentarios y sus excepciones](../../references/coding-standards.md#comentarios-en-el-código) y las ubicaciones de la [comprobación del diff](../../references/coding-standards.md#comprobar-el-diff). Pídele que verifique cada excepción como requisito, incluso sin estándares locales. Aparte de las recomendaciones del estándar, pide solo defectos materiales del alcance: incumplimiento de requisitos, comportamiento que nadie pidió, incumplimiento de una regla obligatoria del estándar aplicable, comportamiento incorrecto, regresiones o riesgos concretos de datos, seguridad y concurrencia. Cada hallazgo material incluye ID estable, severidad (`critical`, `high`, `medium`, `low`), `archivo:línea`, evidencia, condiciones, impacto, corrección mínima y la pantalla o el flujo que lo hace visible. Si el mismo defecto aparece en otros puntos del cambio, el hallazgo los lista con su `archivo:línea` y dice que es un patrón, para corregirlos en una vuelta y no en una pasada por caso. Un hallazgo de estándares cita además la regla en `standard` (archivo y sección). Omite otras preferencias sin respaldo en el estándar. Cero hallazgos es válido.
4. El padre abre el `archivo:línea` de cada hallazgo en la revisión exacta y lo clasifica como aceptado, descartado o no resuelto con una razón basada en lo que leyó ahí. Descarta duplicados, afirmaciones refutadas y ampliaciones que no atiendan el objetivo. Una condición poco frecuente no invalida un impacto material. Un único editor aplica los cambios aceptados y comprueba su comportamiento. El padre prepara la [evidencia visual](../../references/visual-evidence.md#en-el-review) del cambio y de los hallazgos materiales del consolidado.
5. Inicia otra pasada solo si cambios de comportamiento o hallazgos materiales justifican una comprobación independiente; después de la tercera, aplica la decisión de pasada extra. Para una [pasada incremental](../../references/efficient-execution.md#reanudar-y-repartir), confirma base y head por repositorio. Entrega el diff desde el último head revisado, las pruebas vigentes, los consumidores y los contratos afectados. En una pasada ordinaria incluye los hallazgos previos y sus correcciones. Si es ciega, el padre reserva esos antecedentes y compara los resultados después de recibir el dictamen independiente. Amplía el alcance ante historial divergente, cambios de base o riesgo transversal. Conserva el presupuesto por PR y los controles del proyecto. Evita debates entre agentes: una réplica repetida sin evidencia nueva termina como desacuerdo explícito para el padre.

## Entrega y publicación

El padre valida el registro estructurado (incluyendo `depth`) y su captura mediante [comprobaciones portables](../../references/checks-and-hooks.md) y genera el [informe consolidado estandarizado](references/report.md) en el idioma del usuario. Los hooks son opcionales; en Codex prioriza la ejecución directa. Incluye encabezado estandarizado (PR o alcance, `base..head`, profundidad `lite|deep`, modelo y esfuerzo solicitados y efectivos, `CR n/3`, o `CR n/3+` en una pasada extra, recomendación y evaluación de mínimos, incluido el criterio de estándares), atribución de IA, hallazgos materiales con adjudicación del padre, evidencia de pruebas, blast radius, evidencia de seguridad en `deep` (o cualquier defecto obvio en `lite`) y trazabilidad. Declara qué comportamiento se comprobó y qué sigue sin comprobar; tests ausentes, bloqueados o fallidos no se presentan como aprobados.

Destino de salida según [publicar en el PR](references/report.md#publicar-en-el-pr):

- **Si ya existe un PR para el cambio:** publica el informe estandarizado en el PR y conserva también el registro en local.
- **Si aún no existe PR:** conserva el informe estandarizado y el registro en local.
- **Si se invocó directamente con una URL de PR (`revisa <link-del-PR>`):** publica una única revisión de GitHub (`COMMENT`) con el informe general estandarizado y comentarios en línea (`path:line`) en cada línea exacta del diff que falle validaciones, listando en el resumen general los hallazgos que caigan fuera del diff. Es una revisión de solo lectura sobre ese PR: las correcciones se aplican solo si el usuario las pide.

Invocar `revisa` autoriza esa publicación, una vez por consolidado. Si el usuario pidió no publicar o el proyecto prohíbe esa publicación, conserva el informe en local y dilo.

Al publicar, usa revisiones de solo comentario (`COMMENT`): `APPROVE` y `REQUEST_CHANGES` cuentan en GitHub como la decisión de una persona y requieren que el usuario los pida de forma expresa. En repositorios públicos, redacta el impacto de un defecto de seguridad sin su vector de ataque y propón un aviso privado de seguridad del repositorio, porque el PR lo lee cualquiera antes de que exista el arreglo. Las correcciones cosméticas, de formato o documentación sin cambio de comportamiento no disparan otra pasada.
