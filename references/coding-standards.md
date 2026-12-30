# Estándares de código

`CODING_STANDARDS.md`, en la raíz de cada repositorio, dice cómo debe quedar el código de ese repositorio: reglas que un revisor puede comprobar en un diff. `AGENTS.md` o `CLAUDE.md` dicen cómo trabajar en el repositorio (comandos, flujo, permisos) y apuntan al estándar. `dirige` implementa con él, `revisa` revisa contra él y [`estandares`](../skills/estandares/SKILL.md) lo crea, lo actualiza y le propone reglas nuevas tras una revisión humana.

Cada repositorio tiene el suyo. En un conjunto con Git submodules, cada hijo guarda las reglas de su stack y el padre guarda las comunes y una tabla que dice qué archivo rige cada ruta.

## Comentarios en el código

El código es la documentación. Está prohibido añadir comentarios en el código y las pruebas, salvo que sean imprescindibles. La regla rige también sin `CODING_STANDARDS.md`. Expresa la intención con nombres, tipos, estructura y pruebas. Una explicación separada puede quedar obsoleta al cambiar el comportamiento.

Solo se admite una explicación cuando omitirla pueda provocar un error grave y concreto que ni el código ni las pruebas puedan prevenir. En ese caso escribe la frase mínima junto a la decisión y justifica la excepción en el informe. Que un comentario sea útil, breve o explique el porqué no basta.

Las cabeceras narrativas, los tickets, el JSDoc por propiedad y los pasos de una prueba están sujetos a la misma prohibición. Lleva el contexto del cambio al informe o al PR. Si una licencia, una herramienta, el usuario o una regla obligatoria del proyecto exige texto en el código, incluye solo el mínimo exigido.

### Comprobar el diff

Al integrar con `dirige` o iniciar `revisa` por separado, el padre examina todos los comentarios nuevos o modificados por el encargo, incluidos los de fin de línea, los bloques de documentación y los docstrings. Para un solo archivo que se lee completo basta el diff. Si el cambio de código abarca varios archivos o se lee por partes, localiza los candidatos con el [helper](../scripts/patch_signals.py) en cada repositorio afectado.

```sh
python3 -I <plugin>/scripts/patch_signals.py comments --repo <raíz> --base <base>
```

Usa el checkout del head revisado. Añade `--uncommitted` para incluir cambios locales y archivos nuevos. Pasa al revisor las ubicaciones que sigan vigentes y reutiliza el mapa solo si cubre el mismo diff.

El campo `comments` agrupa por archivo los números de línea de posibles comentarios. Verifica cada excepción en contexto porque el recuento no demuestra necesidad. El helper busca líneas completas en extensiones conocidas y puede omitir bloques, docstrings y comentarios al final de línea. Revisa directamente en el diff esos casos y lo que falte por `truncated` o `skipped`. Si falta Python o el checkout, o si falla el comando, usa el diff completo.

- Al integrar, elimina cada comentario que no cumpla una excepción. Si al quitarlo se pierde claridad, mejora el código o la prueba. Deja intacto el trabajo ajeno.
- Al revisar, incluso una sola infracción exige cambios. Regístrala como hallazgo material (`material: true`) y marca `requirements` como `not_met` mientras siga abierta. Agrupa las repeticiones por patrón con sus ubicaciones y la corrección mínima. Solo cita `standard` si también se incumple una regla del proyecto. Sin estándar local, `standards` sigue en `not_applicable`.

## Formato

```markdown
# Estándares de código: servicio-ejemplo

Stack: Python 3.12, FastAPI, SQLAlchemy 2, pytest. Comprobaciones: `make lint`, `make test`.

## Tipos
- Toda función pública lleva anotaciones de tipo completas. (automatizada: mypy `disallow_untyped_defs`)
- `Any` explícito solo en adaptadores de terceros que carecen de tipos.

## Errores
- Los endpoints devuelven errores con `ProblemDetail`; nunca un `dict` armado a mano. Así el cliente tiene un solo formato que interpretar.
- Recomendada: nombra las excepciones propias por la causa, no por la capa.

## Pruebas
- Cada endpoint nuevo trae una prueba de su camino de error.
```

- **Secciones por tema.** Cada encabezado agrupa reglas de un tema y es lo que se cita. Mantén los títulos estables: renombrarlos rompe las citas de revisiones abiertas.
- **Una regla por viñeta**, en una frase que se pueda comprobar en el código. Añade el porqué cuando no sea obvio y un ejemplo cuando la regla sola sea ambigua.
- **Obligatoria por defecto.** Empieza con `Recomendada:` una preferencia: se revisa, pero no bloquea.
- **Automatizada.** `(automatizada: <herramienta> <regla>)` marca la regla que ya comprueba un linter, el sistema de tipos o un test. La etiqueta cubre solo lo que esa regla de la herramienta comprueba: si la viñeta pide más, sepárala. La revisión manual omite la regla cuando esa comprobación corre en el PR o en la sesión sobre los archivos cambiados, y la revisa si no corre.
- **Comprobaciones.** Nombra los comandos que el proyecto ya tiene; la configuración vive en sus archivos y no se copia aquí.
- **Cita.** Un hallazgo o un brief citan `archivo § sección`, por ejemplo `services/api/CODING_STANDARDS.md § Errores`, y opcionalmente el ancla: `services/api/CODING_STANDARDS.md#errores`.

## Padre con submódulos

El `CODING_STANDARDS.md` del padre lleva dos secciones fijas:

```markdown
# Estándares de código: plataforma-ejemplo

## Reglas comunes
- Los contratos entre servicios se definen en `contracts/` y se versionan; un cambio incompatible sube la versión mayor.
- Ningún servicio lee la base de datos de otro.

## Enrutamiento
| Ruta | Estándar | Stack | Cuándo aplica |
| --- | --- | --- | --- |
| `services/api/` | `services/api/CODING_STANDARDS.md` | FastAPI | Todo cambio bajo `services/api/` |
| `apps/web/` | `apps/web/CODING_STANDARDS.md` | TanStack Start | Todo cambio bajo `apps/web/` |
| `contracts/` | `CODING_STANDARDS.md` | OpenAPI | Cambios de contrato; además de los estándares de cada servicio afectado |
```

- **Reglas comunes**: aplican a todo el conjunto. Un hijo puede declarar una excepción en su archivo, nombrando la regla común que sustituye.
- **Enrutamiento**: una fila por submódulo y por cada carpeta con reglas propias. La primera columna es la ruta y la segunda el archivo, ambas entre comillas invertidas y relativas al padre. El helper lee esas dos columnas y la última, el cuándo.
- El `AGENTS.md` del padre (o su `CLAUDE.md`) lleva una línea como: «Antes de editar, lee `CODING_STANDARDS.md` y el estándar del hijo que indique su tabla de enrutamiento». Quien abra `dirige` en el padre la ve sin cargar ningún skill. El `AGENTS.md` de cada hijo apunta a su propio archivo.

Un monorepo sin submódulos usa la misma tabla para sus carpetas, o un `CODING_STANDARDS.md` dentro de cada carpeta.

## Resolver qué estándares aplican

```sh
python3 <plugin>/scripts/coding_standards.py resolve --repo <raíz> --path <ruta> [--path <ruta> ...]
git diff --name-only -z <base>...HEAD | python3 <plugin>/scripts/coding_standards.py resolve --repo <raíz> --paths-from - --null
```

Usa `-z` con `--null`: sin ellos, Git entrecomilla y escapa los nombres con acentos y el helper no los reconoce.

`state` resume el resultado: `applies` si algún estándar rige las rutas, `none` si se comprobó que ninguno las rige y `unknown` si puede haber reglas que el mapa no leyó (un hijo sin inicializar, una ruta con enlaces simbólicos, un padre visto solo desde el hijo). Decide con `state`, no con `found`: `unknown` nunca equivale a «no hay estándares».

Para cada ruta devuelve los archivos que la rigen, del más general al más específico: cada `CODING_STANDARDS.md` en sus carpetas desde la raíz, más los que le asigne una tabla de enrutamiento. Una ruta de submódulo (un gitlink que cambió en el padre) recibe también el estándar del hijo. Sin rutas, mapea el conjunto. Lista los encabezados citables de cada archivo y estos problemas:

| Código | Qué significa |
| --- | --- |
| `NO_STANDARDS` (en `paths[].unknown`) | Ningún estándar rige esa ruta. |
| `SUBMODULE_NOT_INITIALIZED` | El hijo no está en el checkout: su estándar es desconocido, no inexistente. |
| `STANDARDS_FILE_UNSAFE`, `SUBMODULE_UNSAFE` | El archivo o el hijo se alcanza por un enlace simbólico o no es un archivo normal: no se lee y su estándar es desconocido. |
| `REPOSITORY_WITHOUT_STANDARDS` | El padre tiene estándar y ese hijo no; rigen solo las reglas comunes. |
| `SUBMODULE_NOT_ROUTED`, `ROUTING_TABLE_MISSING` | La tabla de un repositorio con submódulos, en cualquier nivel, no tiene una fila exacta para un hijo directo, o falta. |
| `ROUTE_TARGET_MISSING`, `ROUTE_TARGET_UNVERIFIED` | Una fila apunta a un archivo que no existe, o que está en un hijo ausente o bajo un mapa perdido, aunque el destino sea además un enlace. Se comprueban todas las filas de cada estándar leído, también las de un estándar de carpeta que apareció al resolver otra ruta. Un destino enlazado da `STANDARDS_FILE_UNSAFE`, no `ROUTE_TARGET_MISSING`. |
| `AGENTS_POINTER_MISSING` | Ni `AGENTS.md` ni `CLAUDE.md` de ese repositorio nombran `CODING_STANDARDS.md`. |
| `GITMODULES_UNREADABLE`, `SUBMODULE_PATH_INVALID`, `REPOSITORIES` en `truncated` | Se perdió el mapa de submódulos de un repositorio: su `.gitmodules` no se pudo leer o interpretar (o supera 256 KiB), o el mapa llegó al tope de 128 repositorios o 16 niveles de anidamiento. Cada ruta bajo el repositorio afectado (el que no pudo leer su `.gitmodules`, o el hijo que el tope dejó fuera) lleva `SUBMODULE_MAP_INCOMPLETE` en `paths[].unknown`, aunque ya la rijan otros estándares, y una fila que apunta dentro de él, en cualquier estándar, da `ROUTE_TARGET_UNVERIFIED` con el archivo de la fila y su destino. `state` queda en `unknown`. |
| `INPUT` o `PATHS` en `truncated` | Se cortó la entrada de rutas: más de 4 MiB en `--paths-from` (`INPUT`) o más de 2000 rutas (`PATHS`). Las rutas que faltan no se resolvieron y `state` queda en `unknown`; las que sí entraron conservan su resultado, `NO_STANDARDS` incluido. Divide la lista en lotes. |
| `STANDARDS_FILE_TRUNCATED` | El archivo supera el tope de lectura de 256 KiB: solo sus líneas completas dentro del tope están en el mapa y las secciones y filas posteriores faltan. `state` queda en `unknown`. Léelo a mano o divídelo en archivos más pequeños enrutados desde la tabla. |
| `PARENT_STANDARDS_NOT_READ` | `--repo` es un submódulo y su padre tiene estándar: sus reglas comunes también rigen y este mapa no las incluye. |

Ejecútalo desde la raíz del conjunto, con las rutas relativas al padre: así cada ruta recibe las reglas comunes y las del hijo. Si el alcance elegido es solo un hijo y aparece `PARENT_STANDARDS_NOT_READ`, lee también el `CODING_STANDARDS.md` del padre, sin ampliar el alcance del cambio. El helper solo lee y no interpreta las reglas. Si falta Python, abre los archivos de las carpetas de cada ruta y la tabla del padre a mano.

**Precedencia.** Una instrucción expresa del usuario y el `AGENTS.md` o `CLAUDE.md` del repositorio mandan sobre el estándar. Entre estándares manda el más específico. Un conflicto se declara en el brief o en el informe; no se resuelve en silencio.

## Implementar con estándares

`dirige` aplica esta sección cuando `resolve` devuelve `state: applies` o `state: unknown`.

1. Antes de dividir, resuelve los estándares de las rutas que el plan prevé tocar, en el padre y en cada hijo.
2. Cada brief nombra los archivos y secciones que rigen sus archivos, con la indicación de leerlos antes de editar y de declarar en su informe cualquier regla que no pudo cumplir y por qué. Entrega las rutas de los archivos, no una copia: el hijo los lee del checkout.
3. Un hijo ausente (`SUBMODULE_NOT_INITIALIZED`) que haya que tocar se inicializa según [trabajo desde el repositorio padre](submodules.md); después se resuelve otra vez. Si `state` sigue en `unknown`, el brief y el informe final dicen qué estándar quedó sin leer.
4. Antes de la compuerta de revisión, resuelve otra vez con las rutas realmente cambiadas y entrega el resultado a `revisa`.
5. El informe final nombra los estándares aplicados por repositorio, o dice que no había.
6. Si el encargo atendió comentarios de una revisión humana, el informe final ofrece la [retro de `estandares`](../skills/estandares/references/retro.md), que propone convertirlos en reglas o comprobaciones.

## Revisar contra estándares

`revisa` tiene dos ejes en `lite` y en `deep`:

- **Spec**: ¿el cambio construyó lo pedido, ni más ni menos? Un requisito sin cumplir y una funcionalidad que nadie pidió son hallazgos. Es el criterio «Requisitos acordados».
- **Estándares**: ¿el código cumple las reglas que rigen sus rutas? Es el criterio «Estándares del proyecto».

1. El padre ejecuta `resolve` desde la raíz del conjunto con los archivos cambiados de cada repositorio revisado, como rutas relativas a esa raíz, y entrega su salida al revisor junto al diff.
2. El revisor lee los archivos y comprueba cada regla aplicable en las líneas cambiadas y en lo que esas líneas tocan. Una regla automatizada se omite si su herramienta corrió y pasó; si no corrió, se revisa.
3. Cada incumplimiento es un hallazgo con su campo `standard`: `{"file": "<ruta relativa>", "section": "<encabezado>"}`. Una regla obligatoria es material: su severidad depende del impacto, y `low` es lo normal para una regla sin efecto en el comportamiento. Una `Recomendada:` es no material: queda en el consolidado, no bloquea y no va como comentario en línea.
4. El criterio `standards` del informe es `no cumple` si queda algún incumplimiento obligatorio abierto; si no, `no verificado` cuando `state` es `unknown` o el revisor no pudo leer un estándar, y `cumple` en otro caso. El validador rechaza un criterio `cumple` o `no aplica` junto a un hallazgo material abierto con `standard`.
5. Si el diff cambia, crea, borra o renombra un `CODING_STANDARDS.md` o un archivo al que una tabla enruta, en la base o en head, resuelve también en la base (por ejemplo en un worktree de la base) y compara. El cambio de una regla es parte del cambio revisado: se adjudica contra el encargo, y una regla retirada o relajada sin que nadie lo pidiera es un hallazgo. El código se revisa contra la versión de la base mientras ese cambio de regla no esté aceptado.
6. Solo con `state: none` la revisión es la de siempre: el criterio `standards` queda `no aplica` con la evidencia «No hay CODING_STANDARDS.md que rija las rutas cambiadas». Puede sugerirse `estandares` en el informe; la ausencia no es un hallazgo.

Un estándar no amplía el alcance: una regla incumplida en código que el cambio no tocó queda fuera del informe.
