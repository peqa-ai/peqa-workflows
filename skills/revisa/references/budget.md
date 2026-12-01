# Presupuesto por PR

Un CR es una ejecución independiente de revisión que inicia este flujo. La guía recomendada es tres por PR, no tres por head, agente o hilo. Pasar de ahí es una decisión del padre o de la persona, registrada como pasada extra. Las revisiones humanas y los bots ajenos no son ejecuciones que este skill inicie. Un revisor a la vez evita amplificar el presupuesto mediante conversaciones paralelas.

El padre es dueño del contador y de los informes. Los hijos no escriben el registro ni abren nuevas revisiones. El helper incluido reserva de forma atómica: dos padres locales no obtienen el mismo número de pasada, y una cuarta solo entra como extra con motivo y solicitante. Su estado vive bajo el `git-common-dir`, fuera de los archivos versionados del proyecto.

Para PRs de varios repositorios o submódulos, sigue [revisión del conjunto](../../../references/submodules.md#revisar-el-conjunto): cada PR conserva su historial y presupuesto. Una prueba ejecutada por el padre no es una nueva pasada independiente; un nuevo revisor sí lo es, aunque solo compruebe tests.

Usa la ruta absoluta del helper incluida en esta instalación:

```sh
python3 "$REVIEW_BUDGET_SCRIPT" inspect --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL"
python3 "$REVIEW_BUDGET_SCRIPT" init --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL" --prior-used 0
python3 "$REVIEW_BUDGET_SCRIPT" reserve --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL" --head "$REVIEW_HEAD" --depth "$REVIEW_DEPTH" --model "$REVIEW_MODEL" --effort "$REVIEW_EFFORT"
python3 "$REVIEW_BUDGET_SCRIPT" reserve --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL" --head "$REVIEW_HEAD" --depth "$REVIEW_DEPTH" --model "$REVIEW_MODEL" --effort "$REVIEW_EFFORT" --reason "$REVIEW_REASON" --requested-by "$REVIEW_REQUESTED_BY"  # pasada extra
python3 "$REVIEW_BUDGET_SCRIPT" verify --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL" --head "$REVIEW_HEAD" --token "$REVIEW_TOKEN"
python3 "$REVIEW_BUDGET_SCRIPT" claim --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL" --head "$REVIEW_HEAD" --token "$REVIEW_TOKEN"
python3 "$REVIEW_BUDGET_SCRIPT" finish --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL" --token "$REVIEW_TOKEN" --status completed
```

`REVIEW_BUDGET_SCRIPT` apunta a `scripts/review_budget.py` de este skill. `reserve` acepta `--depth` (`lite` o `deep`), `--model` y `--effort` para conservar la profundidad y la configuración solicitada de cada pasada en el registro; `verify`, `claim`, `inspect`, `attach` y `migrate` preservan esos metadatos. Los tres son opcionales: un `--model` o `--effort` vacío no registra nada, y las pasadas de registros anteriores siguen contando sin ellos. `REVIEW_PR_URL` es la URL web HTTPS completa, por ejemplo `https://github.com/equipo/proyecto/pull/42`. El helper acepta ese formato también en hosts GitHub Enterprise; normaliza host, propietario/repositorio, puerto HTTPS por defecto y slash final, y descarta query/fragment. Guarda la URL canónica y deriva una identidad con SHA-256. Hosts o repositorios distintos mantienen contadores distintos. Otros formatos de proveedor requieren un adaptador antes de usar este controlador; no los reduzcas a un número.

## Pasadas extra

A partir de la cuarta, `reserve` exige `--reason` (qué arreglos o hallazgos comprueba) y `--requested-by` (la persona que la pidió, o el padre si la decidió él). Sin ambos devuelve `EXTRA_PASS_REASON_REQUIRED` y no consume nada. Con ambos admite la pasada, guarda `extra`, `reason` y `requested_by` en el registro y devuelve `label` (`CR 4/3+`), `extra: true` y la advertencia `BEYOND_RECOMMENDED_PASSES`, también impresa en stderr como `WARNING BEYOND_RECOMMENDED_PASSES: …`. Dentro de la guía, `label` es `CR n/3` y los dos campos son opcionales. `inspect` informa `extra_used`.

`verify` y `claim` admiten una reserva más allá de la tercera solo si el registro guarda `extra`, `reason` y `requested_by`, y la devuelven con `label`, motivo y solicitante; si no, responden `EXTRA_PASS_REASON_REQUIRED` sin admitirla. Así queda cubierta la reserva ordinaria que `attach` o `migrate` desplazan más allá de tres. Para documentar esa decisión sin consumir otra pasada, antes del despacho:

```sh
python3 "$REVIEW_BUDGET_SCRIPT" justify --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL" --token "$REVIEW_TOKEN" --reason "$REVIEW_REASON" --requested-by "$REVIEW_REQUESTED_BY"
```

`justify` solo acepta una reserva pendiente, sin despacho y más allá de la guía. Repetir la misma decisión no cambia nada; reemplazar una ya documentada devuelve `EXTRA_PASS_ALREADY_DOCUMENTED`. Si decides no hacer esa pasada, ciérrala con `finish --status cancelled`; su consumo se conserva. `finish --status completed` también exige la decisión documentada más allá de tres. Una pasada que `attach` o `migrate` llevan más allá de la guía sin decisión documentada guarda `merged_from` con la identidad de origen, y el consolidado la muestra.

El consolidado se contrasta con este registro: `review_checks.py` exige que `trace.cr` nombre la última pasada con su ordinal y su marca (`CR 4/3+`) y el render añade el motivo y el solicitante de cada pasada extra. Ver [informe consolidado](report.md).

La inicialización requiere un conteo anterior verificado; puede superar tres si el historial lo prueba. Usa cero únicamente si sabes que todavía no se inició ninguna revisión de ese cambio. Los estados `failed` y `cancelled` conservan el consumo de la reserva.

Antes de enviar al revisor, `verify` comprueba el recibo sin escribir; `claim` admite un único despacho de ese token de forma atómica. Ninguno reserva otra pasada. Un token ya admitido no se puede reutilizar en otra sesión o worktree. Si usas el guard de [hooks opcionales](../../../references/checks-and-hooks.md#presupuesto-antes-de-despachar), él realiza `claim`; la ruta directa, preferida en Codex, lo ejecuta antes de llamar a la herramienta. No realices ambas admisiones. Un fallo no devuelve la reserva y `finish` conserva su consumo.

Antes de crear el PR usa una identidad estable como `change-feature`. Cuando exista el PR, inicializa su identidad con el historial de revisiones propias de ese PR y une los registros para conservar ambos consumos:

```sh
python3 "$REVIEW_BUDGET_SCRIPT" attach --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL" --from-id change-feature
```

Los aliases anteriores deben redirigir al mismo contador y no pueden reasignarse a otro PR. Si un alias heredado resuelve a `pr-N`, primero migra esa identidad a su URL probada; `attach` no sustituye la migración. Una nueva rama, push, checkout o agente no lo reinicia. Guarda el informe de cada pasada y las decisiones del padre junto al registro o en la ubicación privada de artefactos del entorno. Al entregar incluye contador, URL/identidad, revisión y ruta del registro.

## Registros de un borrador anterior

Una identidad antigua `pr-42` es ambigua. El helper bloquea iniciar un PR con ese número mientras exista un registro antiguo sin asociar. Verifica a qué URL corresponde usando recibos e historial; no lo infieras del remoto predeterminado. Cuando la asociación esté probada:

```sh
python3 "$REVIEW_BUDGET_SCRIPT" migrate --repo "$REVIEW_REPO" --pr-url "$REVIEW_PR_URL" --from-id pr-42
```

La migración conserva todas las reservas, une un destino existente sin duplicar tokens y redirige la identidad antigua de forma atómica. Repetir la misma asociación es idempotente; asociarla a otro PR falla. Si el registro mezcló varios PRs o no puede identificarse, el historial queda desconocido: reconstruye los consumos con evidencia antes de continuar. No borres ni reinicies el contador para sortear ese bloqueo.

Los worktrees del mismo repositorio comparten el contador. Un clon independiente u otra computadora no comparte automáticamente ese directorio. En un handoff transmite e importa el conteo y los recibos antes de revisar; si no puedes reconstruir el historial, informa presupuesto desconocido y reconstrúyelo antes de iniciar otro CR. No uses comentarios en GitHub para transportar el registro.
