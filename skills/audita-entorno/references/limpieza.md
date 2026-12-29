# Decidir qué cambiar y comprobar el resultado

## Priorizar

| Indicio | Comprobación | Medida reversible |
| --- | --- | --- |
| Mucha entrada nueva al empezar tareas pequeñas | Compara una sesión nueva y una reanudada del mismo tipo. Identifica las entradas que el cliente realmente carga. | Mueve ejemplos largos a una referencia enlazada y conserva el criterio para leerla. Prueba una tarea que la necesita y otra que no. |
| Reglas de otras áreas o skills repetidos | Determina si hay un generador, alias o espejos de clientes diferentes. Comprueba rutas mixtas y tareas que solo cambian pruebas. | Acota reglas específicas en la fuente canónica, regenera sus copias y verifica las dos rutas. |
| MCP disponible sin llamadas observadas | Incluye tareas infrecuentes, permisos, conexión diferida y herramientas equivalentes. Descarta que el periodo sea insuficiente. | Si el usuario lo elige, desactiva temporalmente una integración en un perfil de prueba. Verifica que puede restaurarse y que las tareas habituales conservan acceso. |
| El consumo crece al reanudar o delegar | Separa el trabajo del responsable y los hijos. Busca búsquedas duplicadas, contexto heredado y resultados repetidos. | Conserva objetivo, decisiones, revisión exacta y dudas. Entrega a cada agente sus fuentes y criterio de cierre según la [guía de ejecución](../../../references/efficient-execution.md). |
| Se vuelcan logs o se repiten pruebas costosas | Comprueba vigencia de entradas, dependencias y servicios. Identifica qué repetición exige el proyecto. | Resume el resultado y conserva el log privado. Reutiliza solo [evidencia verificable](../../../references/execution-evidence.md). |
| El usuario quiere recuperar espacio | Mide bytes en disco por separado. Comprueba propietario, referencias, procesos activos y archivos locales o ignorados. | Recomienda el mecanismo de mantenimiento del cliente si permite revisar candidatos. No borres historiales, credenciales, cachés, ramas ni worktrees por antigüedad. |

Ejemplo con datos ficticios. Dos perfiles contienen la misma guía de 8 KiB. La tarea abre un solo perfil y no hay medición del contexto inicial. Conserva las dos copias mientras compruebas cómo se distribuyen. Si la guía general obliga a leer ejemplos de interfaz al cambiar el backend, prueba mover esos ejemplos y mantener visible la regla que los exige en tareas de interfaz.

## Aplicar con control

Separa recomendación y ejecución. Cuando falte una decisión, presenta un cambio específico con alcance, impacto y reversión. Para una modificación autorizada, conserva el estado inicial sin copiar secretos al informe, usa el mecanismo nativo o una rama aislada y comprueba el diff. Si es una máquina compartida, no cambies la configuración global para arreglar un solo proyecto. Ante pérdida de acceso o cobertura, revierte solo el cambio propio si es seguro. Informa del bloqueo si la restauración requiere otra autorización.

## Comparar

Mantén constantes tarea, modelo, esfuerzo y criterio de aceptación cuando sea posible. Anota versiones, muestra y mezcla de proyectos. Compara entrada nueva, caché, reanudaciones, delegaciones, repeticiones, fallos y correcciones humanas. Si existe registro fiable, divide los tokens de los intentos comparables entre sus entregables aceptados. Incluye intentos sin entrega y deja el indicador sin calcular si no hay aceptaciones o falta el denominador.

Un día con menos actividad no demuestra eficiencia. Describe los factores que cambiaron, conserva los resultados desfavorables y evita atribuir mejoras de calidad o cuota a la reducción de bytes. Mantén las garantías de seguridad, aislamiento, revisión independiente y validación. No programes recordatorios, ejecutes pruebas de pago ni cambies modelos o cuentas sin un pedido que los cubra.
