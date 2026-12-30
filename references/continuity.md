# Continuidad entre sesiones

Al cerrar una fase, antes de una pausa larga o al retomar un hilo grande, conserva lo que permite continuar sin repetir trabajo. Hazlo en el turno disponible. No despiertes al modelo para vigilar el consumo ni resumas después de cada llamada.

## Elegir cuándo cambiar

Usa la entrada de la última generación, incluida su lectura de caché, como aproximación al contexto. No sumes llamadas ni uses el total de la sesión, el tamaño del archivo, el número de mensajes o el máximo de la ventana. La pausa se mide desde la última actividad real antes de retomar, sin contar tiempo de ejecución de una tarea aún activa.

El [helper de continuidad](../scripts/continuity.py) usa Python 3.10 o posterior. Resuelve `PEQA_PLUGIN` desde la instalación de confianza. Puedes pasar las cifras observadas directamente, también para un modelo como Neon dentro de T3. Omite los valores desconocidos.

```sh
python3 -I -B "$PEQA_PLUGIN/scripts/continuity.py" advise \
  --input-tokens 230000 --cached-tokens 205000 --phase-change
```

Si ya tienes autorización para analizar un JSONL de una sesión de Codex o Claude Code, usa [los contadores locales](../skills/audita-entorno/references/medicion.md#consumo). Cambia `codex` por `claude` según el formato. No abras registros internos de un host para suplir una capacidad ausente.

```sh
python3 -I -B "$PEQA_PLUGIN/skills/audita-entorno/scripts/audit.py" usage codex "$SESION" |
  python3 -I -B "$PEQA_PLUGIN/scripts/continuity.py" advise --audit --idle-minutes 75
```

Son umbrales experimentales para contextos amplios. Respeta los límites más bajos del cliente. La prioridad es la primera condición que se cumple.

| Condición observada | Acción |
|---|---|
| Al cambiar de fase con al menos 200.000 tokens, o al retomar tras 60 minutos con al menos 120.000 | `consider_fresh` · Prepara el resumen y valora una sesión limpia si ya puedes prescindir del historial. |
| Al menos 120.000 tokens, cambio de fase o pausa de 60 minutos | `prepare` · Prepara el resumen y mantén el hilo. |
| No hay contador fiable ni una transición conocida | `unknown` · Continúa sin inferir el tamaño. |
| Resto | `continue` · Sigue en la sesión. |

Una lectura de caché de cero en una entrada de al menos 200.000 activa `large_uncached_input`. No demuestra caducidad ni predice la próxima llamada. Si hay mucha reutilización y queda trabajo estrechamente relacionado, cambiar puede encarecer la siguiente entrada. Un valor desconocido se representa con `null`. La salida solo orienta. Un error del helper deja el hilo intacto.

## Preparar el resumen

Redacta el resumen a partir de decisiones verificadas, con las referencias mínimas que necesita el siguiente responsable. Usa la versión exacta por repositorio o activo. Incluye cambios locales, dependencias, controles obligatorios, pruebas vigentes y sus límites, aprobaciones pendientes y una sola acción siguiente. Escribe explícitamente lo que falta. Conserva el original en el host. Si no cabe una decisión esencial, enlaza una fuente autorizada y accesible o continúa en el hilo.

`brief` valida y compacta JSON recibido por entrada estándar. Admite hasta 16 KiB, 300 palabras en los valores y los campos del ejemplo, todos obligatorios y de una línea. No genera un resumen a partir del historial. Devuelve los textos en claro sin guardarlos. No le pases secretos, conversaciones ni logs. Usa un canal privado y evita incluir contenido real en argumentos o historial de shell. Tanto `brief` como `advise` salen con código 2 ante entradas inválidas.

```sh
python3 -I -B "$PEQA_PLUGIN/scripts/continuity.py" brief <<'JSON'
{
  "objective": "Validar el corte de apertura",
  "version": "montaje r12",
  "sources": "original y montaje r12, tramo 00:12 a 00:18",
  "acceptance": "La acción coincide con la narración y pasa la revisión completa",
  "state": "Corte ajustado, exportación pendiente",
  "decisions": "Mantener la voz aprobada",
  "evidence": "Revisión del tramo en r11, caducada al cambiar el corte",
  "pending": "Comprobar el montaje final con audio, sin autorización para publicar",
  "next_action": "Exportar r12 y revisar a velocidad normal"
}
JSON
```

En revisión ciega prepara una entrada aparte con `brief --blind`. Solo admite `objective`, `version`, `sources` y `acceptance`. El padre comprueba que esos textos y las fuentes no revelen conclusiones previas. El validador comprueba la estructura, no el significado. Conserva fuera del encargo los dictámenes y el registro de rondas.

Al reanudar, contrasta el resumen con el encargo vigente y los originales. El resumen no concede permisos. Verifica la base, el head y los cambios locales por repositorio con [la preparación incremental](efficient-execution.md#reanudar-y-repartir). Si cambia la revisión, falta evidencia o hay contradicciones, vuelve a las fuentes. Conserva los límites de revisión y la coordinación pendiente. No publiques el resumen como memoria del proyecto.

## Reducir repeticiones

- Conserva un índice breve de rutas, tramos y versiones consultadas. Revisa el cambio y sus dependencias cuando varíe un archivo. Una lectura parcial o una ruta idéntica no demuestran que el contenido esté cubierto.
- `check_repetitions` señala llamadas repetidas de la auditoría o del recuento explícito `--repeated-calls`. Comprueba cambios de estado antes de omitirlas. Actualiza las tareas cuando cambie el plan o el resultado. Usa avisos del host para esperas largas cuando existan.
- Guarda la salida extensa de las pruebas en privado y devuelve el código de salida, fallos pertinentes y ubicación. Reutiliza solo [evidencia vigente](execution-evidence.md). Repite los controles exigidos o afectados.
- Para investigación, guion, edición y revisión, entrega a cada fase los originales necesarios, sus versiones y los intervalos relevantes. Una selección de fotogramas puede orientar la inspección. Conserva la reproducción completa con audio y cualquier otra comprobación exigida para aceptar el resultado.

## Qué puede automatizar T3 Code

Contrasta el esquema vivo antes de actuar. La referencia son los contratos de `t3_thread_read`, `t3_thread_send`, `t3_queue` y `schedule_task` expuestos por T3 Code 0.1.18. Aplica las [reglas de coordinación](../skills/dirige/references/coordination.md#ruta-t3).

1. En una transición autorizada, comprueba el destino y su estado con `t3_thread_read`. Las fechas ayudan a verificar una pausa. Si la interfaz no ofrece tokens, omite el contador. Esta versión no ofrece en esas herramientas un disparador al cruzar un umbral.
2. Si el usuario pidió renovar la sesión de un hilo existente, verifica que esté inactivo, sin preguntas, trabajos pendientes ni mensajes en cola. Desde un coordinador autorizado puedes enviar el resumen verificado mediante `t3_thread_send` con `freshContext: true` y `mode: "queue"`. Inicia una sesión del proveedor sin el contexto anterior. El envío puede activar trabajo y no comprueba el estado de forma atómica. No lo uses sobre el propio turno, para interrumpir, como reintento sin verificar ni para iniciar una revisión independiente. Si falta control, deja el resumen listo para el siguiente turno.
3. Solo si se pidió programar una tarea repetitiva independiente, `schedule_task` con `freshSession: true` permite reutilizar el hilo con una sesión limpia por ejecución. El encargo debe indicar cómo recuperar el estado desde una fuente autorizada. No cambies una tarea que dependa del historial sin resolver esa dependencia.

En otros hosts sigue [las capacidades disponibles](runtime-tools.md). El helper no envía mensajes ni programa tareas. Si la renovación pierde una decisión o aumenta el retrabajo, vuelve al original y ajusta el resumen. Compara [consumo y calidad por entregable](../skills/audita-entorno/references/limpieza.md#comparar) incluyendo la preparación y la recuperación del contexto.
