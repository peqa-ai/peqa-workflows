# Selección y ejecución del revisor

Elige primero el modelo revisor y la profundidad (`lite` o `deep`), y luego aplica la sección correspondiente al entorno del agente principal que coordina la revisión. Registra el modelo y el esfuerzo solicitados, los admitidos y la identidad efectiva que exponga el host; lo que el modelo diga de sí mismo no es evidencia de identidad.

## Selección de modelo y profundidad

`revisa` ofrece cuatro modelos revisores y dos profundidades:

| Modelo | Cuándo se recomienda |
| --- | --- |
| **Astra 6.3** | Backend, lógica de negocio compleja, esquemas, integridad de datos y seguridad, salvo que la sesión actual ya corra en Astra. |
| **Opus 5.6** | Uso general, frontend y full-stack; alternativa sólida para backend al diversificar respecto al modelo de la sesión. |
| **Neon 4** | Uso general, frontend y full-stack; alternativa sólida para backend al diversificar respecto al modelo de la sesión. |
| **Sol 6.2** | Tareas simples, cambios pequeños y revisiones ligeras. |

Profundidades disponibles:

| Profundidad | Cobertura | Cuándo se recomienda |
| --- | --- | --- |
| **`lite`** | Requisitos funcionales, defectos materiales, regresiones, casos borde y pruebas. Omite la auditoría completa OWASP/NIST SSDF salvo que se detecte un defecto de seguridad obvio. | Cambios pequeños, directos o de bajo riesgo. |
| **`deep`** | Todo lo de `lite` más seguridad dedicada (OWASP Top 10, NIST SSDF, autenticación, autorización, aislamiento de tenants, concurrencia, integridad de datos, secretos y dependencias) y blast radius completo. | Backend, autenticación, dinero o contabilidad, migraciones, cambios multirrepositorio o alto riesgo. |

### Regla de diversidad con la sesión actual

1. Cuando el host exponga el modelo de la sesión actual, recomienda otra familia de modelos que encaje con el dominio y la complejidad del cambio. Por ejemplo, en backend con sesión Opus 5.6 o Neon 4 se recomienda Astra 6.3. Si la sesión ya corre en Astra, se diversifica a Opus 5.6 (con Neon 4 como alternativa inmediata). En frontend o uso general con sesión Opus 5.6 se recomienda Neon 4, y viceversa.
2. El modelo de la sesión es el que declara el host: las instrucciones de sesión del cliente, el catálogo o el estado de T3 u Orca, o la configuración del CLI. Lo que el modelo crea de sí mismo no cuenta. Si el host no lo expone, o solo da un marcador como `auto` o `default`, decláralo de forma expresa y recomienda solo por dominio y complejidad.
3. Antes de preguntar, comprueba qué modelos tienen ruta en este host con la sección de tu entorno, sin iniciar ninguna ejecución. Un modelo sin ruta se muestra como no disponible y no se recomienda mientras otro la tenga.
4. Usa el helper incluido para calcular de forma determinista el orden de opciones y la recomendación:

```sh
python3 "$REVIEW_PLAN_SCRIPT" recommend \
  --domain backend --complexity standard --risk auth \
  --session-model "$SESSION_MODEL" \
  --available "gpt-6.3-astra" --available "claude-opus-5-6"
```

`REVIEW_PLAN_SCRIPT` apunta a `scripts/review_plan.py` de este skill. Acepta `--domain` (`backend`, `frontend`, `fullstack`, `simple`, `general`), `--complexity` (`simple`, `standard`, `complex`), `--risk` repetible (`auth`, `authorization`, `money`, `ledger`, `migration`, `security`, `multi_repo`, `concurrency`, `schema`, `data_integrity`, `high_risk`), `--session-model`, `--requested-model`, `--requested-depth` y `--available` repetible, uno por modelo con ruta; omite `--available` si no pudiste comprobar las rutas.

Pasa al helper las versiones que confirmó el host. Ofrece una opción por familia y prefiere la versión más reciente de la tabla con ruta. Si solo hay una ruta anterior compatible (Astra 6.2 u Opus 5.5), la muestra con su versión real. Un nombre sin versión como `astra` designa la versión de la tabla. Conserva cualquier versión explícita que pidió el usuario. Si el helper no la reconoce, compruébala directamente en el catálogo y evita sustituirla por el nombre de familia.

De la salida del helper usa `model_options` y `depth_options` en ese orden, `questions_needed` para saber qué preguntar, `session_model_disclosure` para declarar una sesión no detectada y `available` para marcar los modelos sin ruta. Si `selected_model_available` es `false`, dilo antes de reservar y ofrece las opciones con ruta. Si `selected_model_matches_session` es `true`, declara en el informe que el revisor comparte modelo con la sesión.

### Pregunta en una sola ronda

Pregunta al usuario qué modelo y qué profundidad quiere en **una única ronda** con dos preguntas, una por campo, usando [la interfaz de preguntas](../../../references/runtime-tools.md#preguntas-al-usuario) y colocando la opción recomendada primero en cada una. Si la interfaz admite menos de cuatro opciones, muestra las primeras en el orden del helper y nombra las demás en el texto de la pregunta. Si el usuario ya indicó el modelo o la profundidad en su pedido, respeta esa elección y pregunta solo lo que falte; si indicó ambos, no preguntes. Esta selección no consume rondas de `idea` ni pasadas de revisión, y vale para todas las pasadas de ese PR.

En una ejecución no interactiva donde nadie puede responder, aplica la recomendación de modelo y profundidad y decláralo en la trazabilidad del informe.

Resuelve `$REVIEW_AGENT`, `$REVIEW_MODEL` y `$REVIEW_EFFORT` a partir del catálogo vivo del host elegido (catálogo de T3, guía instalada de Orca o CLIs disponibles). No inventes identificadores de modelo ni aliases de esfuerzo no confirmados por el host. Salvo indicación del usuario, pide el esfuerzo más alto que el host admita para ese modelo en `deep` y su esfuerzo predeterminado en `lite`.

## Agente principal en T3 Code

Lee primero la selección, preguntas pendientes y ciclo de tareas de [herramientas del entorno](../../../references/runtime-tools.md). Usa el catálogo y la ruta de orquestación del host, también cuando el padre sea Claude. Consulta `orchestrator_capabilities` según su política de una consulta por hilo; no la repitas si ya hay un resultado válido para esa ejecución.

Localiza en el catálogo el proveedor que ofrezca el modelo elegido (`$REVIEW_MODEL`), verifica las opciones de esfuerzo admitidas (`$REVIEW_EFFORT`) y envía los IDs exactos dentro de `target.providerInstanceId`, `target.model` y `target.options`. Utiliza `delegate_task` con rol de revisión y brief de solo lectura. Cada pasada es una nueva tarea. Conserva `taskId` y sigue su `next`; el padre retoma la adjudicación cuando llegue la finalización.

Una ruta deshabilitada o rechazada en T3 no se elude con un CLI. Si la ruta del modelo elegido no está disponible, el fallback ya autorizado por este skill es un revisor independiente del motor actual a través de una ruta que el host permita. Respeta sus reglas para elegir delegación T3 o subagente nativo. Informa la limitación, el modelo solicitado y el modelo efectivo. Si tampoco existe esa ruta, informa revisión incompleta.

## Agente principal en Orca, fuera de T3 Code

Aplica esta sección cuando [herramientas del entorno](../../../references/runtime-tools.md#detectar-y-elegir) identifica Orca. Es la ruta preferida dentro de Orca porque la revisión queda visible como un worker. Antes de reservar comprueba que `"$ORCA" status` responde, donde `$ORCA` es el ejecutable de `ORCA_CLI_COMMAND`; carga la guía con `"$ORCA" skills get orchestration`, y verifica que el agente seleccionado (`$REVIEW_AGENT`) está disponible y autenticado sin leer archivos de credenciales. Si algo falla, usa la sección del cliente del padre sin consumir una pasada por Orca.

Lanza cada pasada como un worker nuevo en el checkout revisado, `$REVIEW_REPO`, que puede no ser el workspace de Orca de la sesión:

```sh
"$ORCA" orchestration worker-start --agent "$REVIEW_AGENT" \
  --model "$REVIEW_MODEL" --effort "$REVIEW_EFFORT" \
  --worktree "path:$REVIEW_REPO" --task-title "revisa ($REVIEW_DEPTH): PR $PR_NUMBER" \
  --spec-file "$REVIEW_PROMPT" --json
```

`$REVIEW_PROMPT` vive fuera del código revisado. Omite `--effort` si el agente o la versión de Orca no admiten ese parámetro según `skills get orchestration`; `--effort` solo vale junto a `--model`. Un `worker-start` iniciado consume la pasada aunque falle después. Si su recibo trae `failedStage`, no lo repitas: sigue la recuperación de esa guía y reserva otra pasada para la ruta del cliente del padre; si eso supera la guía de tres, aplica antes la decisión de [pasada extra](budget.md#pasadas-extra).

Orca no limita al worker a solo lectura, así que el brief lo prohíbe: no edita, no hace commit ni push, no publica comentarios ni revisiones en GitHub y no inicia workers ni subagentes. Antes de lanzarlo, el padre anota HEAD y `git status --porcelain` del checkout y de sus submódulos, y no edita mientras el revisor trabaja. Si ejecuta pruebas que el revisor pide, anota los archivos que esas ejecuciones generan. Al recibir `worker_done` repite la comprobación. Si algo cambió y no viene de esas ejecuciones, la pasada no vale como revisión independiente: informa qué cambió, consérvalo sin restaurarlo por tu cuenta y decide con el usuario.

El informe llega en el `worker_done` del revisor; si el aviso indica un `check`, ejecútalo para leerlo completo. Registra el modelo y el esfuerzo solicitados y lo que `worker-show` exponga del efectivo; si no lo expone, decláralo desconocido. Un worker que se detiene sin `worker_done`, un timeout o un informe incompleto no constituyen aprobación. Una comprobación posterior se lanza como un worker nuevo: el anterior ya conoce sus conclusiones y la defensa del autor, y deja de ser un revisor fresco.

Si Orca no responde, sigue la sección del cliente del padre con el modelo elegido o su fallback autorizado.

## Agente principal en Codex, fuera de T3 Code

Usa un subagente nativo con selección explícita de `$REVIEW_MODEL` y `$REVIEW_EFFORT` cuando el cliente los admita. Si el modelo elegido pertenece a otro proveedor y hay un CLI ya instalado y autenticado (por ejemplo `claude -p` con herramientas de solo lectura `Read,Grep,Glob`), puedes usarlo sin instalar proveedores ni iniciar login. Si el cliente no puede ejecutar el modelo seleccionado, utiliza el fallback independiente del motor actual y decláralo. Registra el esfuerzo como desconocido si el host no lo expone.

## Agente principal en Claude Code, fuera de T3 Code

Primero comprueba si hay una ruta nativa verificada al modelo elegido (`Agent` cuando corresponda a un modelo Claude admitido por el host). Si el modelo elegido pertenece a otro proveedor y hay un CLI ya instalado y autenticado (por ejemplo Codex CLI comprobado con `codex --version`, `codex exec --help` y `codex login status`, sin leer archivos de autenticación), ejecútalo en modo solo lectura; no instales otro proveedor, inicies login ni pidas credenciales como parte de una revisión.

Ejemplo parametrizado con Codex CLI (ajusta las opciones a lo que indique la instalación real):

```sh
codex -a never exec \
  --model "$REVIEW_MODEL" \
  -c "model_reasoning_effort=\"$REVIEW_EFFORT\"" \
  --sandbox read-only --ephemeral \
  --cd "$REVIEW_REPO" --json --color never \
  --output-last-message "$REVIEW_REPORT" \
  - < "$REVIEW_PROMPT" > "$REVIEW_EVENTS" 2> "$REVIEW_ERRORS"
```

El padre prepara un prompt fresco de solo lectura, con fuentes y requisitos, y rutas de resultados fuera del código revisado. Mantén las reglas del proyecto y limita conectores y herramientas del revisor a inspección autorizada. El sandbox de shell no concede permiso para mutaciones mediante conectores.

Inspecciona exit code, integridad del informe, eventos y revisión cubierta. Configurar modelo y esfuerzo demuestra qué se solicitó; si el backend no expone identidad de ejecución, declara ese límite. Un fallo, timeout o informe incompleto no constituye aprobación.

Si falta el binario, autenticación, modelo, esfuerzo o ejecución, usa un subagente fresco del motor actual. Este fallback está autorizado por el usuario y no requiere otra pregunta. Si el intento anterior ya empezó, reserva otra pasada para el fallback. Si eso supera la guía de tres, aplica la decisión de [pasada extra](budget.md#pasadas-extra); sin ella, entrega revisión incompleta y evidencia del padre.

## Contexto que recibe el revisor

Incluye objetivo y requisitos originales, profundidad elegida (`lite` o `deep`), ruta de fuentes, base y revisión exactas, diff y archivos nuevos, alcance, mapa de repositorios, la salida de `coding_standards.py resolve` sobre los archivos cambiados, la de `patch_signals.py comments` con la [regla de comentarios](../../../references/code-comments.md), el `REVIEW.md` de la base si existe y checks observados o pendientes. Adjunta el [mapa de partida del blast radius](validation.md#analizar-blast-radius) que ejecutó el padre. Pide la búsqueda de pruebas disponibles, solicitudes de ejecución al padre, análisis de blast radius y veredicto según [pruebas e impacto](validation.md), además de hallazgos materiales con ID estable, severidad, `archivo:línea`, evidencia, condiciones, impacto, corrección mínima y la pantalla o el flujo que hace visible cada uno, con un defecto repetido como un solo hallazgo de patrón, según [una pasada](../SKILL.md#una-pasada). Si el cambio modifica comportamiento, pide un borrador Mermaid del flujo antes/después que el padre verificará. En `deep`, incluye [los controles de seguridad](security.md), las ediciones y fuentes contrastadas y los mínimos aplicables; en `lite`, indica que se omite la auditoría completa OWASP/NIST SSDF salvo que aparezca un defecto de seguridad obvio. Pide evidencia suficiente para que el padre prepare [el consolidado](report.md). La revisión es de solo lectura, sin más agentes, edición ni acciones en GitHub. Para una comprobación posterior añade hallazgos abiertos y cambios desde la pasada anterior, manteniendo la misma base del cambio.
