# Medir sin exponer contenido

## Inventario

Resuelve `SKILL` desde la carpeta de este skill instalado en una fuente de confianza. `PROYECTO` es la raíz física elegida. El helper usa la biblioteca estándar de Python 3.10 o posterior en sistemas POSIX. No necesita ejecutar el código del proyecto. Sin esas capacidades, usa solo metadatos de las herramientas disponibles y declara los límites.

```sh
python3 -I -B "$SKILL/scripts/audit.py" inventory "$PROYECTO"
```

La salida agrupa bytes y cantidad de archivos para entradas conocidas de Codex y Claude, reglas Markdown inmediatamente debajo de `.claude/rules` y `SKILL.md` de primer nivel en `skills`, `.agents/skills`, `.claude/skills` y `.codex/skills`. Usa otro inventario para cada raíz autorizada, por ejemplo un paquete instalado. No recorre el disco, submódulos, cachés de plugins ni directorios de reglas anidados. Si hay instrucciones heredadas, perfiles, reglas de organización o configuraciones de usuario, indícalos aparte. Una ruta ausente no prueba que el cliente carezca de esa capacidad.

- `path_headers` cuenta indicios de `paths:` en la cabecera. Verifica los patrones y qué archivos toca la tarea antes de concluir que una regla aplica.
- `repeated_copies` cuenta copias adicionales de archivos no vacíos idénticos. `duplicates` señala las carpetas o entradas de hasta diez grupos de copias, sin revelar sus nombres internos. Comprueba localmente el origen y el consumidor. Dos clientes pueden necesitar espejos del mismo documento. No sumes sus tamaños como si ambos llegaran a cada sesión.
- Solo con permiso para leer la configuración añade `--configs`. Procesa `.mcp.json` y `.codex/config.toml` de esa raíz, incluidos posibles campos privados. Solo devuelve recuentos de declaraciones y marcas explícitas de desactivación. TOML requiere Python 3.11. No lee archivos de credenciales ni ejecuta servidores. No redirijas el contenido de una configuración al modelo.
- `omitted` indica problemas o límites. Se omiten enlaces, archivos especiales y archivos de inventario de más de 1 MiB. Se consideran hasta 1024 entradas por carpeta y 64 MiB de datos. Usa rutas físicas sin enlaces ni segmentos `..`. El código 2 indica que no se pudo leer la entrada de forma segura.

Contrasta los recuentos con la lista efectiva del cliente y con las herramientas que expone la sesión, incluidas las de carga diferida. Comprueba metadatos de descubrimiento por separado de las instrucciones que se abren al invocar el skill. Distingue acceso de uso observado. Si solo ves la lista, informa disponibilidad. Para medir contexto inicial hacen falta mediciones del cliente en sesiones comparables.

## Consumo

Elige ventanas completas de igual duración y zona horaria. Anota qué equipos, proyectos y tipos de tarea cubres y qué periodos faltan. Usa primero contadores del cliente y, si el proyecto ya lo activó, el [registro de PEQA](../../../references/usage.md). Consultar un entorno no autoriza habilitar registros. El registro del plugin solo cubre invocaciones observadas de sus propios skills.

Si el usuario autoriza procesar el historial local, elige un JSONL representativo de una sola sesión por llamada. Puede contener mensajes privados. Procesa el archivo donde reside, sin copiarlo a otra máquina ni imprimir sus líneas. No uses este comando para leer el historial interno de un host que exige su propia herramienta.

```sh
python3 -I -B "$SKILL/scripts/audit.py" usage claude "$SESION_CLAUDE"
python3 -I -B "$SKILL/scripts/audit.py" usage codex "$SESION_CODEX"
```

| Fuente reconocida | Qué cuenta | Qué evita |
| --- | --- | --- |
| Claude Code, registros `assistant` con `message.id` y `usage` | Última lectura válida por mensaje. Entrada nueva incluye escritura de caché, lectura de caché aparte y salida aparte. | Sumar varias veces el mismo mensaje al recibir bloques de herramientas. |
| Codex, eventos `event_msg/token_count` con `info.total_token_usage` | Última captura acumulada de la sesión. Resta `cached_input_tokens` de la entrada. | Sumar capturas acumuladas o volver a añadir razonamiento ya incluido en la salida. |

Los formatos varían. Valida las unidades y campos antes de comparar. Una captura acumulada puede incluir actividad anterior al tramo exportado. El helper no recorta por fecha. No agregues fragmentos, copias, sesiones bifurcadas o contadores del proxy que incluyan las mismas solicitudes. Si el host no ofrece datos por invocación, conserva sus totales separados. Para otro formato usa sus contadores documentados o declara la carencia.

`last_input` indica la entrada total y la parte leída de caché de la última generación observada. En Claude incluye entrada directa, escritura y lectura. En Codex usa `last_token_usage` al avanzar el contador. No reconstruye una llamada a partir del acumulado. Sin una medición válida, con omisiones o tras una compactación sin otra llamada devuelve `null`. Para decidir si conviene preparar un resumen, pasa la salida a [continuity.py](../../../references/continuity.md#elegir-cuándo-cambiar).

`tool_calls` cuenta identificadores distintos de bloques `tool_use` o eventos `response_item/function_call`. `mcp_calls` es solo el subconjunto con nombre que empieza por `mcp__`. Otros formatos o llamadas indirectas pueden quedar fuera. Una llamada no garantiza éxito. Los nombres y argumentos no salen del helper.

`agent_calls` reconoce solicitudes de `Task`, `Agent`, `spawn_agent` y `mcp__t3_code_direct__delegate_task`. `compactions` cuenta marcas de compactación de contexto. `repeated_calls` compara nombre y argumentos dentro del proceso para detectar repeticiones con identificadores distintos. No expone los argumentos ni sus huellas. Comprueba si hubo cambios entre llamadas antes de considerar una repetición evitable. Una consulta de estado o una prueba repetida tras un arreglo puede ser necesaria.

Se rechazan archivos con identificadores de sesión contradictorios o de más de 64 MiB. El análisis se detiene ante una línea mayor de 1 MiB, 100 000 registros o un reinicio de contadores acumulados. Con `omitted` no vacío, la muestra es parcial. `tokens: null` significa que no hay total fiable. No lo conviertas en cero ni extrapoles un precio a partir de este resumen.

Para atribuir gasto, separa primero por cliente, modelo, rol y tipo de tarea según fuentes fiables. Si el padre incluye al hijo, elige un solo nivel para el total. Un proxy puede volver a registrar el mismo tráfico. No deduzcas qué cuenta pagó una llamada por el nombre del modelo. La cuota restante y sus reinicios requieren lecturas del proveedor. Una caché grande puede ser útil si disminuye la entrada nueva.
