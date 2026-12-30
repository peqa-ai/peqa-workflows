# PEQA workflows

Nueve skills para auditar el entorno de agentes, decidir, implementar con agentes, diseñar interfaces, revisar, mantener estándares de código, redactar documentos formales en lenguaje claro y conservar contexto entre sesiones. Funcionan en **Codex y Claude Code**, también dentro de **T3 Code** y de **Orca**, con integración propia en ambos. Se adaptan al proyecto donde los uses.

`0.34.0` · Borrador público para revisión manual · [Licencia MIT](LICENSE)

## Para quién es

PEQA workflows está pensado para equipos. Busca que el trabajo salga igual de bien cada vez, lo haga quien lo haga:

- Cada cambio termina en un PR y la persona decide si se mezcla.
- Cada PR pasa por una revisión independiente, con tres pasadas como guía.
- Las decisiones y convenciones del proyecto se guardan como memorias, y la siguiente sesión las recupera antes de empezar.

Desde `0.32.0`, `dirige` resuelve un arreglo acotado directamente y [reparte el trabajo](references/efficient-execution.md) cuando conviene separar entregables. Por ejemplo, «corrige el mensaje de error y comprueba su prueba» puede quedarse con el padre. «Actualiza el contrato y sus dos clientes» permite separar responsables. Ambos conservan la revisión y los controles del proyecto.

El padre [prepara el contexto](references/efficient-execution.md#preparar-una-tarea) una vez con `task_context.py`. El selector da prioridad a las rutas concretas y a los términos distintivos del proyecto. Para retomar un cambio puedes decir «revisa lo que cambió desde el último commit revisado y comprueba qué pruebas siguen vigentes». El padre contrasta el historial y los [recibos privados](references/execution-evidence.md) con la revisión actual. El [registro opcional](references/usage.md) calcula tokens por entregable cuando se han observado ambas cifras.

## Cómo se reparte el trabajo

`dirige` mantiene al agente padre a cargo de la entrega. Desde `0.23.0`, al empezar lee la memoria del proyecto con el helper de `memoria-extraer`, sin que tengas que pedirlo, y pasa a cada subagente las notas pertinentes. Antes de editar, descubre sesiones relacionadas y acuerda quién toca los recursos compartidos. Todo cambio termina en un PR contra la rama principal, como borrador mientras el trabajo sigue. Ningún commit se queda solo en local ni va directo a la rama principal. Al terminar te pregunta si quieres mezclarlo: la decisión es tuya.

```mermaid
flowchart TD
    accTitle: Coordinación de una implementación con PEQA
    accDescr: El recorrido principal baja en una columna. dirige coordina el trabajo, los subagentes implementan por partes, el padre integra y verifica, y la entrega es un PR abierto con evidencia, que se mezcla solo si el usuario lo decide. A un lado, con enlaces punteados de ida y vuelta, dirige consulta si hace falta a memoria-extraer al empezar, a idea para decidir y a ui-design para la dirección visual, y el padre pide a revisa revisiones independientes, como máximo 3 por PR, cuyos hallazgos vuelven a él.

    dirige["dirige<br/>Coordina<br/>el trabajo"]
    consultas["Consultas<br/>memoria-extraer<br/>idea, ui-design"]
    agentes["Subagentes<br/>Implementan<br/>por partes"]
    padre["El padre<br/>Integra<br/>y verifica"]
    revisa["revisa<br/>Guía de 3 por PR"]
    entrega["PR abierto<br/>Con evidencia"]
    mezcla["Mezclar el PR"]

    dirige -->|Trabajo acotado| padre
    dirige -->|Entregables separables| agentes --> padre --> entrega
    dirige <-.-> consultas
    padre <-.-> revisa
    entrega -. "Si tú lo decides" .-> mezcla
    consultas ~~~~ revisa
```

Las consultas punteadas se usan cuando aportan al trabajo. También puedes invocar cada skill por separado.

- Al empezar, `dirige` consulta la [memoria](#memoria-entre-sesiones) por tarea y recupera las notas pertinentes para el encargo. Las contrasta con el estado actual antes de decidir con ellas y pasa a cada subagente las que le sirven, con su procedencia y como contexto, no como órdenes. Sin memoria continúa sin crearla, y el informe final dice qué notas influyeron.
- `idea` cubre producto e implementación, recomienda respuestas y limita la conversación a **3 rondas por iniciativa**.
- Cuando el cambio construye o rediseña interfaz, `dirige` te pregunta si quieres el flujo completo de `ui-design` o un cambio rápido, salvo que ya lo hayas dicho. Con el completo, el padre fija la dirección visual y el inventario del sistema de diseño antes de repartir, y puntúa el resultado. Con el rápido, cada hijo aplica el cambio con los tokens y componentes que ya existen y muestra una captura. En los dos, tokens, tema y componentes compartidos tienen un solo propietario. Consulta [diseño de interfaces](#diseño-de-interfaces).
- Desde `0.26.0`, `dirige` implementa con los `CODING_STANDARDS.md` que rigen las rutas que va a tocar, del padre y del hijo, y `revisa` revisa en dos ejes: **spec** (¿construyó lo pedido, ni más ni menos?) y **estándares** (¿cumple esas reglas?), citando en cada hallazgo el archivo y la sección de la regla. Sin estándares, ambos trabajan como antes y lo dicen. Consulta [estándares de código](#estándares-de-código).
- Desde `0.25.0`, `dirige` aplica una compuerta obligatoria con `revisa` antes de dar por completa la entrega, proponer el merge o mezclar. Cubre todo cambio que pueda alterar comportamiento: código, configuración, esquemas, migraciones, dependencias, CI, infraestructura e instrucciones para agentes. Solo se omite si todo el diff es cosmético (formato, erratas o documentación para personas) o si pides saltarla, y el informe final dice cuál de los dos casos aplicó. Una revisión que pide cambios o queda incompleta deja en suspenso un merge ya pedido hasta que lo confirmes.
- En `0.32.0`, `revisa` te deja elegir en una sola ronda de preguntas entre **cuatro modelos revisores** (**Astra 6.3** recomendado para backend y lógica compleja, **Opus 5.6** y **Neon 4** para uso general y frontend/full-stack, y **Sol 6.2** para tareas simples) y **dos profundidades** (`lite` para revisión funcional rápida y `deep` con seguridad OWASP Top 10 / NIST SSDF y blast radius completo). Cuando el host expone el modelo de la sesión actual, recomienda un modelo distinto que encaje con el dominio; si no lo expone, lo declara y recomienda por dominio y complejidad. Un modelo sin ruta en tu entorno aparece como no disponible y no se recomienda. Si tu pedido ya dice modelo y profundidad, no pregunta. Cuenta todas las revisiones independientes del PR, incluidas repetidas, fallidas y canceladas, con una guía de **3 por PR**. El padre decide qué corregir; se descartan detalles menores y ampliaciones de alcance.
- Desde `0.27.0`, las tres pasadas son una guía y no un tope. Al llegar a la tercera, el padre decide, o te pregunta, si una pasada extra aporta según los hallazgos nuevos. Esa pasada se reserva con motivo y quién la pidió, aparece como `CR 4/3+` con una advertencia y el consolidado dice que superó la guía. Si una pasada extra comprobó los arreglos, la recomendación sale de su resultado, no de haber llegado a tres. Hasta `0.26.0`, el helper rechazaba la cuarta pasada.
- Desde `0.29.0`, las instrucciones siguen [las prácticas de Claude Code para sesiones largas](https://claude.dev/blog/rethinking-claude-code-best-practices/): cada regla va como una frase normal con su motivo, y las que protegen algo irreversible dicen qué las sostiene fuera del prompt. `dirige` pide en la descripción del PR cómo se probó, con el comando y su salida, las decisiones tomadas y, si el cambio toca datos, esquemas, despliegue o un contrato, el riesgo y cómo revertir. Devuelve el informe de un hijo que llegue sin la salida de su comprobación, y un hijo avisa en lugar de editar una prueba que le parece errónea. `revisa` entrega al revisor el `REVIEW.md` de la raíz del repositorio, si existe, leído de la rama base; pide decir cuándo un defecto es un patrón, y el padre abre cada `archivo:línea` antes de adjudicar. `memoria-guardar` cita un archivo con secretos sin abrirlo. El navegador, las capturas y el control de ventanas propios de un host se usan solo en las sesiones de ese host: en T3 Code no se recurre a las herramientas de Orca, ni en Orca a las de T3, aunque el skill del otro esté instalado. Estas frases nuevas se comprobaron con simulaciones, no con sesiones reales.
- Desde `0.28.0`, `revisa` quita la ruta de tu checkout de lo que publica con una sola regla, compartida por el consolidado y por la revisión en línea: redacta el texto libre antes de darle formato, no toca la URL del PR ni las rutas relativas citadas, y comprueba al final el texto que se va a publicar. Una raíz bajo tu directorio personal, `/Users`, `/home` o `/Volumes` se quita en cualquier parte del texto, no solo donde empieza una ruta, y se busca también codificada (URL, Git, JSON). Una raíz corta como `/app` solo se reconoce donde empieza una ruta. Si queda la raíz o una ruta local ajena (`/Users/…`, `/tmp/…`, `~/…`), no publica y te dice cuáles; una ruta ajena citada a propósito se admite con `--allow-path`. Hasta `0.27.0`, esas rutas solo generaban un aviso y la redacción podía alterar una URL o una ruta citada. Consulta [rutas locales en lo publicado](skills/revisa/references/report.md#rutas-locales-en-lo-publicado).
- Si el cambio ya tiene PR, `revisa` publica el informe consolidado estandarizado en el PR (siempre como revisión `COMMENT`, nunca `APPROVE` ni `REQUEST_CHANGES` automáticos, y sin detalles de explotación en repos públicos) además de conservar el registro en local; sin PR, lo conserva en local. Hasta `0.24.0` preguntaba antes de publicar; ahora publica sin preguntar, salvo que le pidas no hacerlo. Al invocar `revisa <URL-del-PR>` directamente, publica en una sola revisión el resumen general y comentarios en línea (`path:line`) sobre cada línea del diff que falle validaciones, listando en el resumen los hallazgos fuera del diff.
- La revisión busca las pruebas disponibles y hace que el padre ejecute las pertinentes: unitarias, integración, E2E u otras. Informa resultados y cobertura pendiente, junto al **alcance del cambio**: servicios, consumidores y datos que podrían verse afectados. Que pasen las pruebas de un servicio no demuestra que funcione toda la integración. Desde `0.22.0`, el helper `blast_radius.py` da al revisor un mapa de partida con los archivos cambiados, quién los menciona fuera del diff y las definiciones eliminadas que siguen en uso; clasificar el impacto sigue siendo su juicio y el del padre. Consulta [pruebas e impacto](skills/revisa/references/validation.md).
- El [informe consolidado](skills/revisa/references/report.md) usa una estructura estandarizada para revisiones `lite` y `deep`, locales o de PR: abre con encabezado (PR o alcance, `base..head`, profundidad, modelo/esfuerzo solicitados y efectivos, `CR n/3` o `CR n/3+`, **aprobación sugerida, cambios requeridos o revisión incompleta** y mínimos) y sigue con hallazgos materiales, adjudicaciones del padre, pruebas, blast radius y seguridad. Adapta el idioma e identifica la generación por IA y al solicitante cuando se conoce.
- En profundidad `deep`, la [revisión de seguridad](skills/revisa/references/security.md) contrasta versiones oficiales de OWASP Top 10 y NIST SSDF, comprueba controles pertinentes al cambio y declara los pendientes. En `lite`, se omite la auditoría completa salvo que aparezca un defecto de seguridad obvio. No equivale a una certificación ni publica aprobaciones en GitHub.
- Los workflows y swarms se usan cuando tú los eliges. La ejecución normal utiliza subagentes.

En T3 se usan las capacidades de **Orchestrator V2** según las reglas del entorno. Desde `0.18.0`, en **Orca** se usan sus workers supervisados con el mismo criterio: subagente nativo si el hijo usa el mismo proveedor y termina en el turno, y worker de Orca para otro proveedor, segundo plano o un worktree aparte. Dentro de Orca, `revisa` lanza al revisor seleccionado como worker parametrizado. Fuera de T3 y de Orca se usan las herramientas nativas de Codex o Claude Code. Si la ruta del revisor elegido no está disponible, se usa el fallback autorizado y se declara el modelo efectivo. Consulta [coordinación entre sesiones](skills/dirige/references/coordination.md), [herramientas del entorno](references/runtime-tools.md), [modelos y profundidad](skills/revisa/references/reviewers.md) y [presupuesto de revisión](skills/revisa/references/budget.md).

## Qué le puedes pedir

| Skill | Ejemplo |
| --- | --- |
| [audita-entorno](skills/audita-entorno/SKILL.md) | "¿Por qué se consume mi cuota tan rápido? Revisa skills, MCP y reanudaciones sin modificar nada". |
| [dirige](skills/dirige/SKILL.md) | "Implementa este cambio y coordina a los agentes". |
| [idea](skills/idea/SKILL.md) | "Cuestiona esta idea, también desde la implementación". |
| [ui-design](skills/ui-design/SKILL.md) | "Diseña la página de precios con los componentes que ya tenemos". |
| [revisa](skills/revisa/SKILL.md) | "Busca fallos materiales antes de cerrar este PR" o "revisa https://github.com/equipo/proyecto/pull/42 con Astra 6.3 en deep". |
| [memoria-guardar](skills/memoria-guardar/SKILL.md) | "Guarda cómo desplegamos este servicio". |
| [memoria-extraer](skills/memoria-extraer/SKILL.md) | "Recupera lo que sabemos de DevOps en este proyecto". |
| [lenguaje-claro-formal-es](skills/lenguaje-claro-formal-es/SKILL.md) | "Revisa esta cotización antes de enviarla al cliente". |
| [estandares](skills/estandares/SKILL.md) | "Crea los estándares de código de este repo y de sus submódulos" o "convierte los comentarios de este PR en reglas". |

## Auditar el entorno de agentes

Desde `0.33.0`, [audita-entorno](skills/audita-entorno/SKILL.md) ayuda a limpiar la configuración de Codex y Claude Code, también en T3 Code y Orca. Empieza por un proyecto y devuelve acciones ordenadas por evidencia y riesgo. Puedes pedir «Compara esta semana con la anterior y dime si delegar nos ahorró trabajo» o «Identifica instrucciones duplicadas y dime qué perdería si desactivo un MCP».

```mermaid
flowchart LR
  accTitle: Auditoría del entorno de agentes
  accDescr: El inventario local permite comparar uso y calidad o señalar las mediciones pendientes. Se priorizan cambios reversibles. Solo se aplican y verifican con autorización.
  A[Alcance autorizado] --> B[Inventario local]
  B --> C{¿Hay mediciones comparables?}
  C -->|Sí| D[Contrastar uso y calidad]
  C -->|No| E[Indicar qué falta medir]
  D --> F[Priorizar cambios reversibles]
  E --> F
  F --> G{¿Cambio autorizado?}
  G -->|Sí| H[Aplicar y verificar]
  G -->|No| I[Entregar el plan]
```

Invócalo con `$peqa-workflows:audita-entorno` en Codex o `/peqa-workflows:audita-entorno` en Claude Code. Por ejemplo, «Revisa solo este proyecto y propón tres cambios reversibles, sin abrir configuraciones privadas ni historiales».

El [helper local](skills/audita-entorno/references/medicion.md) funciona sin llamadas a modelos. El inventario básico no abre historiales ni configuraciones MCP. El tamaño de un archivo no basta para afirmar cuánto cuesta una sesión. Puedes consultar la [guía de limpieza](skills/audita-entorno/references/limpieza.md) antes de aplicar cambios.

## Diseño de interfaces

Desde `0.13.0`, `ui-design` construye o rediseña interfaces desde el sistema de diseño del proyecto. Antes de diseñar busca tokens, tema y componentes, y los reutiliza: una pantalla nueva no recrea botones ni estilos. La identidad visual vive en los valores de los tokens y puede apoyarse en un elemento distintivo que ayude a usar el producto. En `0.14.0` cubre también pantallas nativas en SwiftUI y Jetpack Compose, y comprueba el diff con un helper. Desde `0.15.0`, un subagente de Claude Opus y uno de Codex puntúan sobre 10 cada cambio visual del flujo completo.

### Flujo completo o cambio rápido

Desde `0.19.0`, `ui-design` te deja elegir antes de empezar. El flujo completo planifica, critica y pide la puntuación de dos revisores, y puede tardar bastante. El cambio rápido usa el sistema que ya existe, cumple el mínimo de calidad, ejecuta el helper y te muestra una captura.

```mermaid
flowchart TD
    accTitle: Cómo se elige entre el flujo completo y el cambio rápido
    accDescr: Si tu pedido ya dice rápido o completo, se sigue lo que dijiste. Si no lo dice y invocaste ui-design por su nombre, sigue el flujo completo. En otro caso te pregunta antes de empezar; cuando nadie puede responder durante la sesión, hace el cambio rápido y te ofrece el completo al terminar.

    pedido["Pedido de interfaz"]
    dicho{"¿Ya dijiste<br/>rápido o completo?"}
    nombre{"¿Invocaste<br/>ui-design<br/>por su nombre?"}
    pregunta{"¿Alguien puede<br/>responder?"}
    tu["Eliges tú"]
    completo["Flujo completo<br/>Siete pasos"]
    rapido["Cambio rápido<br/>Sistema y captura"]

    pedido --> dicho
    dicho -->|"Sí"| tu
    dicho -->|"No"| nombre
    nombre -->|"Sí"| completo
    nombre -->|"No"| pregunta
    pregunta -->|"Sí"| tu
    pregunta -->|"No"| rapido
    tu --> completo & rapido
```

- Te pregunta tanto `dirige` como `ui-design` cuando se activa sin que lo nombres, por ejemplo al pedir «ajusta la cabecera». La pregunta recomienda una opción, pero no decide por el tamaño del pedido.
- Para no responderla, dilo en el pedido: «hazlo rápido» o «con todo el proceso de diseño». Lo que dice el pedido manda también cuando invocas el skill por su nombre.
- En una ejecución no interactiva, como `claude -p`, nadie puede responder: hace el cambio rápido y lo dice en el informe.
- `dirige` hace la pregunta junto con sus otras dudas, dentro de las tres rondas de `idea`.
- El cambio rápido no hace plan visual, prueba de intercambio, crítica con señales ni puntuación. Si falta un token o un componente, lo añade al sistema y lo nombra en el informe, que termina ofreciéndote el flujo completo.

### Flujo completo

```mermaid
flowchart TD
    accTitle: Flujo completo de ui-design con el sistema de diseño
    accDescr: ui-design acepta interfaces web, incluidas las apps en webview, y pantallas nativas en SwiftUI o Jetpack Compose, y las lleva por el mismo proceso. Inventaría los tokens y componentes del proyecto. Si hay un sistema en uso, lo extiende; si hay estilos dispersos, consolida lo que toca la tarea; si no hay nada, establece un sistema mínimo. Después planifica con fuentes, aplica la prueba de intercambio, construye desde el sistema, comprueba el diff con el helper y critica el resultado. Por último, Claude Opus y Codex puntúan la interfaz sobre 10: con una media de más de 8 y ninguna nota por debajo de 8 termina; si no, corrige, repite comprobaciones y capturas y vuelve a puntuar, hasta tres rondas.

    web["Web<br/>Navegador o webview"]
    nativa["Nativa<br/>SwiftUI o Compose"]
    inventario["Inventario<br/>Tokens y componentes"]
    extender["Extender<br/>Sistema en uso"]
    consolidar["Consolidar<br/>Estilos dispersos"]
    establecer["Establecer<br/>Sistema mínimo"]
    plan["Plan con fuentes<br/>Prueba de intercambio"]
    construir["Construir<br/>Tokens, componentes, pantalla"]
    helper["Helper<br/>Literales y contratos"]
    critica["Crítica<br/>Capturas, señales y mínimo de calidad"]
    puntuacion["Puntuación<br/>Claude Opus y Codex, sobre 10"]
    listo["Informe"]
    corregir["Corregir<br/>Comprobaciones y capturas"]

    web & nativa --> inventario
    inventario --> extender & consolidar & establecer
    extender & consolidar & establecer --> plan --> construir --> helper --> critica --> puntuacion
    puntuacion -->|"Media de más de 8<br/>y ninguna nota bajo 8"| listo
    puntuacion -->|"Si no"| corregir -->|"Hasta tres rondas"| puntuacion
```

- Desde `0.30.0`, si cambia un flujo, el plan empieza por el recorrido de la persona. Por ejemplo, al reservar una sala revisa qué datos ya se conocen, qué necesita elegir quien reserva y cómo comprueba el resultado. La [guía de producto](skills/ui-design/references/product-ui.md) distingue el resumen del detalle y la [crítica](skills/ui-design/references/critique.md) comprueba qué aportan las repeticiones, los iconos y el color.
- Cada color, tipo y recurso de composición del plan indica su fuente: el encargo, el sistema, una restricción de accesibilidad o un objeto del mundo del tema. La prueba de intercambio compara el plan con el que se haría para un competidor y sustituye lo que coincide.
- Al construir, los valores literales solo viven en los archivos de tokens y cada diferencia es una variante del componente existente. El helper `ui_checks.py` lo comprueba sobre las líneas añadidas respecto a la base, lista los contratos retirados y mide el contraste. Si no puede ejecutarse, el informe deja esa comprobación pendiente. Consulta [las comprobaciones](skills/ui-design/references/design-system.md#comprobaciones).
- Un rediseño conserva lo que otros usan sin verlo: `id` y anclas, nombres de campos, atributos de prueba y analítica, rutas, deep links y metadatos.
- Las pantallas existentes conservan su aspecto. Los cambios del sistema que se notarían en ellas llegan como propuesta en el informe, salvo los que corrigen contraste, foco u otro mínimo de calidad.
- En una app nativa, los componentes de la plataforma son la base y el tema del proyecto les da su identidad. La crítica mide áreas táctiles de 44 pt en iOS y 48 dp en Android, el texto al tamaño máximo del sistema y el modo oscuro. Consulta [pantallas nativas](skills/ui-design/references/native.md).
- Una app en webview, como Tauri, Electron o Capacitor, sigue la ruta web con el tamaño mínimo y el típico de su ventana.
- La lista de señales de interfaz generada se usa después de construir, como auditoría. Si el encargo pide uno de esos estilos, se sigue el encargo.
- Las capturas de la crítica usan las herramientas de la [evidencia visual](#evidencia-visual).
- Después de la crítica, un subagente de Claude Opus y uno de Codex puntúan las capturas de 0 a 10 en nueve criterios, sin ver la autocrítica ni la nota del otro. El resultado es la media de los dos: más de 8 es bueno y más de 9, prácticamente perfecto. Si falta uno, puntúa el otro y el informe dice por qué. La escala es exigente: un criterio con algún hallazgo tiene como mucho 8, y el 10 queda para lo excepcional. Con una media de 8 o menos, o cualquier nota por debajo de 8, se corrige y se puntúa de nuevo, hasta tres rondas. Esta nota no consume el presupuesto de `revisa`. En `dirige`, el padre puntúa el cambio integrado. Consulta [puntuación](skills/ui-design/references/scoring.md).

Si tienes activo otro skill de diseño de interfaces, como `frontend-design`, desactívalo o invoca este por su nombre. Varios skills con la misma descripción compiten, y cada sesión puede cargar uno distinto.

[Pasos y referencias](skills/ui-design/SKILL.md) · [Escenarios probados](tests/ui-design-scenarios.md).

## Documentos formales en lenguaje claro

Desde `0.24.0`, `lenguaje-claro-formal-es` redacta o revisa en español documentos formales para clientes: propuestas, cotizaciones, informes, contratos y correos formales. Combina un registro profesional con las reglas de lenguaje claro de la norma ISO 24495-1 y la Guía panhispánica de lenguaje claro y accesible (RAE y ASALE, 2025).

- **Registro formal:** trato de usted, la empresa por su nombre, sin coloquialismos, humor ni frases de venta. Un dato no se atribuye a un chat o una llamada; se cita la reunión formal con su fecha o se enuncia el hecho.
- **Lenguaje claro:** lo importante primero, una idea por oración, voz activa con el actor nombrado, términos definidos y usados siempre igual, cifras y fechas exactas.
- **Revisión final:** busca palabras que delatan un registro informal y comprueba que no cambiaron precios, alcance, fechas ni el sentido de tablas y diagramas.

Complementa a `unslop`, un skill aparte que no forma parte de este plugin: `unslop` quita lo que suena a IA y este skill cuida el tono formal y el lenguaje claro. Incluye un resumen de esas reglas, así que funciona sin `unslop` instalado. [Reglas](skills/lenguaje-claro-formal-es/SKILL.md) · [Fuentes](skills/lenguaje-claro-formal-es/references/fuentes.md).

## Estándares de código

Desde `0.26.0`, cada repositorio puede tener un `CODING_STANDARDS.md` en su raíz: las reglas de cómo debe quedar su código, escritas para que un revisor las compruebe en un diff. `AGENTS.md` dice cómo trabajar en el repositorio y apunta al estándar. `dirige` implementa con él, `revisa` revisa contra él y `estandares` lo crea, lo mantiene y le añade lo que aprendes en cada revisión humana.

```mermaid
flowchart TD
    accTitle: Cómo circulan los estándares de código
    accDescr: estandares crea el CODING_STANDARDS.md de cada repositorio desde su stack. dirige resuelve qué estándares rigen las rutas que va a tocar y los pasa a cada subagente. revisa comprueba el cambio en dos ejes, spec y estándares, y cada hallazgo de estándares cita su regla. Tras la revisión humana, la retro de estandares propone reglas nuevas, que vuelven al estándar si las apruebas, y sugiere cuáles pasar a linters o tipos.

    stack["Stack del repositorio<br/>Configuración y código"]
    estandar["CODING_STANDARDS.md<br/>Uno por repositorio"]
    dirige["dirige<br/>Briefs con las reglas<br/>de cada ruta"]
    revisa["revisa<br/>Ejes spec y estándares"]
    humana["Revisión humana<br/>Comentarios en el PR"]
    retro["Retro de estandares<br/>Propone reglas"]
    linters["Linters y tipos<br/>Comprobación automática"]

    stack -->|"estandares crea<br/>o actualiza"| estandar
    estandar --> dirige --> revisa --> humana --> retro
    retro -->|"Si lo apruebas"| estandar
    retro -.->|"Lo automatizable"| linters
```

- **Formato.** Secciones por tema y una regla por viñeta. Las reglas son obligatorias; las que empiezan con `Recomendada:` se revisan sin bloquear. Una regla que ya comprueba un linter lleva `(automatizada: …)` y no se revisa a mano mientras ese check corra.
- **`dirige`.** Antes de dividir, un helper dice qué estándares rigen cada ruta prevista. Cada brief nombra los archivos y secciones que su subagente debe leer antes de editar, y el informe final dice cuáles se aplicaron.
- **`revisa`.** En `lite` y en `deep`, el informe suma el criterio «Estándares del proyecto» al de requisitos. Un hallazgo de estándares cita `archivo § sección`, también en los comentarios en línea del PR. Una regla incumplida en código que el cambio no tocó queda fuera.
- **`estandares`.** Crea o actualiza el archivo desde el stack: manifiestos, configuración de linters y tipos, CI y las convenciones que el código ya sigue, con su fuente. Su **retro** lee los comentarios humanos de un PR y propone, uno por uno, reglas nuevas o comprobaciones automáticas. Nada se escribe sin tu aprobación, y todo termina en un PR.

### En un padre con submódulos

Cada hijo tiene su estándar, con las reglas de su stack. El del padre lleva las reglas comunes y una tabla de enrutamiento: qué archivo rige cada ruta y cuándo. El `AGENTS.md` del padre manda leer el estándar del hijo antes de editarlo, así que quien abre `dirige` en el padre lo ve desde el principio.

```markdown
## Enrutamiento
| Ruta | Estándar | Stack | Cuándo aplica |
| --- | --- | --- | --- |
| `services/api/` | `services/api/CODING_STANDARDS.md` | FastAPI | Todo cambio bajo `services/api/` |
| `apps/web/` | `apps/web/CODING_STANDARDS.md` | TanStack Start | Todo cambio bajo `apps/web/` |
```

Un cambio en `services/api/` aplica las reglas comunes del padre y las de la API; uno en `apps/web/`, las comunes y las del frontend. Un hijo sin inicializar tiene estándar desconocido, no vacío, y la revisión lo declara. [Formato, enrutamiento y helper](references/coding-standards.md) · [Retro](skills/estandares/references/retro.md) · [Automatizar reglas](skills/estandares/references/automatizar.md).

### Comentarios en el código

Desde `0.34.0`, el código se escribe sin comentarios salvo donde alguien que lo edite rompería algo sin aviso: una restricción de fuera, una decisión que parece un error o lo que exige una herramienta. Por ejemplo, `// Safari pierde el foco si el diálogo se cierra antes de este frame.` se queda. Se va un `/** Si el panel está abierto. */` sobre `isOpen: boolean`.

- **`dirige`** copia la regla en cada brief. Antes de la revisión lista con un helper los comentarios que añade el cambio y borra los que sobran. El informe final dice cuántas líneas quedan y por qué.
- **`revisa`** los reúne en un solo hallazgo que no bloquea el PR.
- **`ui-design`** ya no anota la fuente de cada token en un comentario: va en su informe.

Los comentarios que ya tenías no se tocan, y una regla concreta de tu proyecto, como documentar cada función exportada, manda sobre esta. El efecto en sesiones reales está por medir. [Regla y helper](references/code-comments.md) · [Por qué cambió](tests/patch-signals-scenarios.md#decisión).

## Evidencia visual

Desde `0.11.0`, `dirige` y `revisa` acompañan cada cambio con evidencia visual: capturas de pantalla si cambia la interfaz y un diagrama antes/después si cambia el comportamiento sin interfaz. Se muestra en la sesión, va en la descripción del PR y acompaña los hallazgos de la revisión.

```mermaid
flowchart TD
    accTitle: Evidencia visual según el tipo de cambio
    accDescr: Un cambio de interfaz se acompaña con screenshots y uno de comportamiento sin interfaz con un diagrama antes y después. La evidencia se muestra en la sesión, se adjunta al PR y acompaña los hallazgos del review, que se publica en el PR cuando existe y queda en local si aún no hay PR.

    cambio["Cambio comprobado"]
    ui["Interfaz visible<br/>Screenshots"]
    back["Comportamiento sin interfaz<br/>Diagrama antes/después"]
    sesion["Sesión"]
    pr["Descripción del PR"]
    review["Review<br/>PR si existe; si no, local"]

    cambio --> ui & back
    ui & back --> sesion & pr & review
```

- Las capturas se toman con Playwright, las pruebas E2E del proyecto o un simulador, usando datos de prueba. El navegador del host de la sesión se usa cuando pediste trabajo de navegador o sus reglas lo indican; las herramientas de otro host no se usan. En T3 Code se ven dentro de la conversación; en la terminal recibes la ruta del archivo.
- Las imágenes se suben al PR con `gh pr create`, `gh pr edit` o `gh pr comment` y la opción `--attach`, disponible desde `gh` 2.99.0. Con una versión anterior quedan en local y el agente lo indica. Una imagen subida no puede borrarse, así que se revisa antes de subirla.
- Los diagramas usan Mermaid, que GitHub dibuja en PRs y comentarios.
- La revisión publicada es un comentario con una recomendación de IA. Aprobar o pedir cambios en GitHub sigue siendo una decisión tuya.
- Documentación, formato, renombres o versiones de dependencias se explican con texto.

[Formato, fuentes y límites](references/visual-evidence.md).

## Limpieza al terminar

Desde `0.10.0`, `dirige` registra los recursos que crea y limpia automáticamente los que ya no necesita al cerrar. Incluye worktrees auxiliares, entornos y temporales propios cuya retirada sea comprobablemente segura. Conserva cambios pendientes, archivos ignorados sin clasificar, commits, evidencia y recursos en uso; el checkout actual permanece disponible. Una espera de CI o una entrega bloqueada conserva lo necesario para continuar.

Para mantener los recursos de una ejecución, pide **«dirige este cambio y conserva los recursos al terminar»**. También puedes pedir `conservar` durante el trabajo, antes de su eliminación. No es una opción de línea de comandos ni activa hooks. La política se ejecuta mediante las instrucciones del skill y las herramientas disponibles; no instala un proceso automático ni garantiza limpieza tras un cierre abrupto del cliente.

El informe final indica qué retiró, qué conservó y por qué, con un registro recuperable fuera de las carpetas eliminadas. La limpieza de worktrees antiguos o cachés compartidas del equipo es un encargo separado. [Política y comprobaciones completas](skills/dirige/references/cleanup.md).

## Varios servicios con Git submodules

**Abre el proyecto en el repositorio padre.** Así el agente puede reconocer los servicios, sus contratos y las dependencias del conjunto, manteniendo los cambios y pruebas en cada repositorio correspondiente.

```mermaid
flowchart TD
    accTitle: PRs de submódulos antes del PR padre
    accDescr: El trabajo se coordina desde el repositorio padre. Se crean primero los PRs de los servicios hijos modificados, se actualizan los punteros a commits publicados y se crea al final el PR del padre con sus dependencias y pruebas.

    raiz["Repositorio padre<br/>Contexto del conjunto"]
    servicioA["PR del servicio A"]
    servicioB["PR del servicio B"]
    punteros["Actualizar gitlinks<br/>Commits publicados"]
    padre["PR del padre<br/>Dependencias y pruebas"]

    raiz --> servicioA & servicioB
    servicioA & servicioB --> punteros --> padre
```

Solo los hijos modificados necesitan PR. Con submódulos anidados se sigue el orden desde los más profundos hacia arriba. El padre puede quedar como borrador mientras se integran los hijos; si un squash o rebase cambia sus SHAs, se actualizan los punteros y se comprueba la combinación final antes de fusionar el padre. [Workflow completo](references/submodules.md).

Cuando pidas guardar memoria de esta arquitectura, se conserva en el padre el contexto transversal: servicios, rutas relativas, responsabilidades y contratos, con sus fuentes. Las notas propias de un hijo conservan su procedencia. Puedes seguir trabajando únicamente en un hijo si ese es tu alcance.

Cada hijo puede tener su `CODING_STANDARDS.md` y el padre una tabla que dice cuál rige cada ruta; `dirige` y `revisa` aplican el del padre y el del hijo que toca el cambio. Consulta [en un padre con submódulos](#en-un-padre-con-submódulos).

## Memoria entre sesiones

Guardas conceptos concretos cuando lo pides. Desde `0.12.0`, `memoria-guardar` abre en ese momento un PR con las notas de proyecto nuevas o modificadas. Una sesión posterior puede recuperar todo o filtrar por tema. Desde `0.16.0`, `dirige` recupera al empezar las notas pertinentes para su encargo. Desde `0.17.0`, `memoria-guardar` te pregunta por cada nota antes de escribirla (guardar, editar o descartar) y, con el PR abierto, si quieres mezclarlo ahora. En T3 ambas preguntas aparecen en la propia interfaz de T3.

```mermaid
flowchart TD
    accTitle: Memoria del proyecto entre dos sesiones
    accDescr: A petición del usuario, memoria-guardar propone las notas y el usuario aprueba cada una. Guarda las de proyecto aprobadas en un PR propio desde la rama principal y las de máquina en el checkout actual. Al final pregunta si mezclar el PR; cuando el usuario acepta, las notas llegan al almacén de la rama principal, que memoria-extraer consulta en otra sesión sin modificarlo, cuando lo pides o al empezar dirige.

    actual["memoria-guardar<br/>Sesión actual"]
    pr["PR de memoria<br/>Solo el almacén de memoria"]
    local[("Notas de máquina<br/>Checkout actual, ignoradas")]
    memoria[(".peqa/memoria<br/>Rama principal")]
    nueva["memoria-extraer<br/>Nueva sesión"]

    actual -->|Notas de proyecto aprobadas| pr
    actual -->|Notas de máquina aprobadas| local
    pr -->|Si eliges mezclarlo| memoria
    memoria -->|Pides recuperar o empieza dirige| nueva
```

Cada repositorio conserva su memoria en `.peqa/memoria`. Antes de escribir, cada nota se te muestra con su alcance y contenido, y nada se guarda sin tu aprobación. Las notas de proyecto llegan a la rama principal mediante su PR; mientras no se mezcle, el PR muestra qué se va a recordar. Las de máquina, como una identidad local de GitHub, quedan en tu checkout y Git las ignora. Si el repositorio no tiene remoto en GitHub o falta `gh`, la nota se guarda en local y el agente lo indica. Se reutiliza `.peqa-stack/memoria` si ya es el único almacén existente.

Se guardan conceptos pequeños con fuente, fecha y verificación. Recuperar una nota no ejecuta sus comandos ni demuestra que siga vigente. Consulta el [formato y los límites](references/project-memory.md).

## Validación y hooks opcionales

La revisión comprueba un registro estructurado y detecta evidencia obsoleta si cambian HEAD, archivos, índice o submódulos. Una admisión atómica impide reutilizar la misma reserva de revisión entre sesiones. Los scripts funcionan por sí solos; los hooks agregan avisos o comprobaciones en el cliente.

```mermaid
flowchart TD
    accTitle: Validadores utilizables con o sin hooks
    accDescr: Los skills ejecutan directamente los validadores. Los hooks opcionales llaman a esos mismos scripts. Ambos reciben un resultado que distingue comprobaciones válidas y pendientes.
    skills["Skills PEQA"] --> scripts["Validadores compartidos"]
    hooks["Hooks opcionales"] -.-> scripts
    scripts --> resultado["Resultado y evidencia"]
```

**Codex prioriza ejecución directa**; su adaptador de hooks es experimental y solo avisa. Claude puede activar comprobaciones de despacho y una única continuación de cierre. Instalar el plugin no configura hooks ni habilita registros. Consulta [configuración, límites y comandos](references/checks-and-hooks.md).

El [registro de uso](references/usage.md) se activa por repositorio y cuenta invocaciones observadas por skill y entorno de ejecución. No guarda conversaciones, código, cuentas ni rutas, y no reconstruye el uso anterior a su activación.

## Trabajar sin aprobar cada paso

Desde `0.20.0`, `dirige` separa lo que puede dejar a las instrucciones de lo que necesita una garantía. Un skill pide una conducta; no puede garantizarla. Si pides un merge, un despliegue o una publicación, o si el checkout guarda secretos, comprueba al empezar, en modo lectura, qué sostiene el entorno. El informe final trae el ajuste que falte, sin aplicarlo. Desde `0.21.0` esa comprobación la hace un script, `environment_guarantees.py`, que lista los archivos `.env*` por nombre sin abrirlos y devuelve solo el ajuste que falta. Antes de preguntarte por un merge comprueba la protección de la rama y los checks del PR.

```mermaid
flowchart TD
    accTitle: Qué acciones necesitan una garantía fuera del prompt
    accDescr: Para cada acción del encargo, dirige pregunta si puede deshacerse en caso de salir mal. Si puede deshacerse, bastan las instrucciones, las pruebas y la revisión. Si no puede deshacerse, comprueba si el servidor, el cliente o el entorno la garantizan. Si la garantía existe, continúa. Si falta, informa y propone el ajuste, y la acción espera tu aprobación.
    accion["Acción del encargo"] --> pregunta{"Si sale mal una vez,<br/>¿se puede deshacer?"}
    pregunta -- "Sí" --> instrucciones["Instrucciones,<br/>pruebas y revisión"]
    pregunta -- "No" --> garantia{"¿La sostiene<br/>el entorno?"}
    garantia -- "Sí" --> continua["Continúa"]
    garantia -- "No" --> propone["Informa, propone el ajuste<br/>y espera tu aprobación"]
```

- **En el servidor:** protección de la rama principal y checks requeridos sobre un CI que corre en cada PR. Valen para cualquier cliente.
- **En el cliente:** reglas que niegan o piden confirmación, y el sandbox de los comandos. En Claude Code van en `.claude/settings.json`; en Codex, en las opciones de sandbox y aprobación.
- **En la entrega:** cada criterio de aceptación se liga a una comprobación que pasa o falla, y cada hijo devuelve el comando y su salida. Si ningún check corre en el PR, el informe lo dice.

Ejemplo: «dirige esta migración y mézclala cuando pasen los checks». Si `main` no exige checks, `dirige` te lo dice antes de mezclar y deja la protección propuesta en el informe final; no añade una pregunta, porque pedir el merge ya lo autoriza. Consulta [qué comprueba y qué propone en cada cliente](references/environment-guarantees.md).

## Instalar

Instala el plugin completo: sus skills comparten referencias y scripts. Una instalación sirve para distintos proyectos.

**Claude Code**

```sh
claude plugin marketplace add peqa-ai/peqa-workflows
claude plugin install peqa-workflows@peqa --scope user
```

**Codex CLI con soporte para plugins**

```sh
codex plugin marketplace add peqa-ai/peqa-workflows
codex plugin add peqa-workflows@peqa
```

Inicia una nueva sesión y selecciona el skill:

- Codex: `$peqa-workflows:dirige`.
- Claude Code: `/peqa-workflows:dirige`.

Desde la versión 0.9.0, los skills se llaman `dirige`, `idea`, `revisa`, `memoria-recuerda` y `memoria-extraer`. El espacio de nombres `peqa-workflows` ya identifica el plugin, por lo que sus nombres dejaron de repetir `peqa-`. Actualiza las invocaciones anteriores; no se instalan alias de los nombres antiguos.

En `0.16.0`, `memoria-recuerda` pasa a llamarse `memoria-guardar`, para que el nombre diga qué hace frente a `memoria-extraer`. Invócalo como `/peqa-workflows:memoria-guardar` en Claude Code o `$peqa-workflows:memoria-guardar` en Codex; el nombre anterior deja de existir y no hay alias. Pedir «guarda…» o «recuerda que…» lo activa; «¿recuerdas…?» o «¿qué sabemos de…?» activan `memoria-extraer`. Las notas guardadas no cambian de ruta, y el registro de uso agrupa los eventos antiguos bajo el nombre nuevo. Si Codex y Claude Code trabajan en el mismo repositorio, actualiza los dos: una versión anterior no lee el registro de uso con el nombre nuevo.

Las versiones `0.5.x` a `0.8.x` usaban nombres como `peqa-dirige`; en `0.9.0` pasa a `dirige`. Las memorias y los contadores de revisión conservan sus rutas y datos. El registro opcional de uso sigue leyendo los nombres históricos y agrupa sus eventos bajo los nombres actuales. `ui-design`, añadido en `0.13.0`, `lenguaje-claro-formal-es`, añadido en `0.24.0`, y `estandares`, añadido en `0.26.0`, no tienen nombre anterior.

<details>
<summary>Probar una copia local sin instalarla globalmente</summary>

```sh
claude --plugin-dir /ruta/al/peqa-workflows
```

También puedes sustituir `peqa-ai/peqa-workflows` por una ruta local en `marketplace add`.

</details>

## Requisitos y validación

- Cliente con acceso al proyecto y herramientas de preguntas y subagentes cuando correspondan.
- Python 3.10+ para los scripts. La memoria requiere shell local y **macOS/Linux**; Windows queda pendiente.
- Los validadores, hooks y registro de uso también requieren **macOS/Linux**. La carga real de hooks en cada cliente debe comprobarse antes de depender de ella; la ruta directa permanece disponible.
- El plugin no incluye modelos ni credenciales, ni depende de TStack.
- Pendiente: validación integral de instalación y coordinación entre sesiones reales.

Desde la raíz del plugin:

```sh
python3 -m unittest discover -s tests -v
```

Antes de publicar, comprueba que [Compatibilidad web](.github/workflows/site.yml) haya pasado para el commit candidato. El control compila la documentación, los diagramas accesibles y el catálogo de [workflows.peqa.ai](https://workflows.peqa.ai) con el README de ese commit. Puedes ejecutarlo manualmente desde Actions. La publicación de una versión estable permite que ambos sitios recojan el catálogo.

Las pruebas usan repositorios temporales y datos sintéticos. También comprueban el paquete: que los tres manifiestos coincidan, que cada skill se llame como su carpeta y que los enlaces relativos de la documentación existan. [El CI](.github/workflows/ci.yml) ejecuta la misma suite en cada PR, en Linux y macOS.

Para comparar dos versiones de un skill con sesiones reales, o el plugin contra no tenerlo, usa [el banco de medición](tests/bench/README.md). Para medir si una petición en lenguaje natural carga el skill correcto y elegir entre descripciones, usa [los evals de activación](tests/evals/triggering/README.md). En ambos, cada sesión llama al modelo y cuesta dinero.

## Licencia

[MIT](LICENSE). Puedes usar, modificar y distribuir el plugin, también con fines comerciales y en productos cerrados, conservando el aviso de copyright y la licencia. Se proporciona sin garantía.
## Contribuir

Antes de añadir o modificar un skill, lee las [convenciones del proyecto](AGENTS.md). `CLAUDE.md` importa ese mismo archivo.

## Fuentes

La entrevista toma como referencia conceptual a [Matt Pocock](https://github.com/mattpocock/skills). Las instrucciones son propias. `ui-design` parte de una revisión del skill [`frontend-design`](https://github.com/anthropics/claude-plugins-public/tree/main/plugins/frontend-design) de Anthropic y de otros skills de diseño, y de las pruebas registradas en [sus escenarios](tests/ui-design-scenarios.md). Sus medidas de contraste y de pantallas nativas citan WCAG, Apple y Android en [crítica](skills/ui-design/references/critique.md) y [pantallas nativas](skills/ui-design/references/native.md#fuentes). Los dos ejes de revisión, spec y estándares, y la retro que lleva los comentarios de revisión humana al estándar o a un linter toman como referencia conceptual [esta entrevista](https://www.youtube.com/watch?v=mU8WKII1gpk) (minutos 37 a 43 y 49 a 52); `estandares` y su formato son propios. `lenguaje-claro-formal-es` cita la norma ISO 24495-1, la Guía panhispánica y guías públicas de lenguaje claro en [sus fuentes](skills/lenguaje-claro-formal-es/references/fuentes.md). El empaquetado sigue las referencias de [OpenAI](https://developers.openai.com/plugins/build/plugins) y [Claude Code](https://code.claude.com/docs/en/plugins-reference); los contratos de T3 se citan en [herramientas del entorno](references/runtime-tools.md).
