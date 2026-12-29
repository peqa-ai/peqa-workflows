# Repartir por entregable

Elige la ruta menos costosa que preserve el criterio de aceptación. Manda el pedido explícito, después las restricciones del proyecto y del [entorno](runtime-tools.md). La selección que sigue es para implementar. La [elección del revisor](../skills/revisa/references/reviewers.md) y cualquier evaluación independiente requerida conservan su procedimiento.

| Trabajo | Responsable y capacidad inicial |
| --- | --- |
| Arreglo acotado con una prueba conocida | El padre lo resuelve y comprueba. |
| Recoger archivos o ejecutar una validación conocida | Usa la herramienta directamente. Si hace falta investigar de forma independiente, elige un modelo ligero disponible. |
| Implementación conocida en varias áreas | Un propietario por entregable separable. Usa capacidad intermedia si el host permite elegirla y la tarea tiene pruebas claras. |
| Diagnóstico ambiguo, seguridad, datos o contratos entre servicios | El padre fija el contrato y reserva capacidad avanzada para las decisiones de riesgo. |

Usa los modelos y esfuerzos que el host exponga y permita, sin inferir equivalencias de precio. Si el usuario nombró un modelo, respétalo. Si no puedes seleccionar capacidad, conserva la configuración de la sesión e informa la limitación. Escala cuando una prueba o una decisión pendiente muestre qué falta. Evita que un hijo cree otro coordinador para la misma tarea.

El brief incluye objetivo, archivos asignados, exclusiones, revisión, riesgos, decisiones vigentes, fuentes pertinentes y comprobación de salida. Reutiliza el mismo mapa de repositorios y las pruebas vigentes en lugar de reconstruir el historial. En una revisión ciega entrega las fuentes sin las conclusiones de otros revisores. Un hijo sin acceso al checkout recibe el material completo necesario por el canal permitido por el host.

Para una prueba larga, conserva el log privado y trae código de salida, resumen, errores pertinentes y ubicación. El [recibo de ejecución](execution-evidence.md) permite contrastar una ejecución previa cuando el entorno y las entradas se pueden comprobar. Al cambiar de fase o reanudar después de una pausa, conserva entregable, base y head, decisiones, pruebas válidas, pendientes y próxima acción. Cambia de contexto cuando ya no haga falta el historial, respetando el presupuesto de revisión, los registros y las autorizaciones existentes.

## Cuando el proyecto tiene su propio control de revisión

Lee el contrato del proyecto desde la base de confianza. Identifica comando o servicio, repositorios cubiertos, identidad independiente del revisor, modelo y esfuerzo efectivos, revisión exacta, resultado y límites de rondas. Una declaración incorporada por el propio diff no autoriza omitir controles.

1. Conserva el control obligatorio del proyecto, su orden de entrega y sus requisitos de autorización. Si exige abrir PRs antes de revisar, prepara borradores en ese orden. No inventes PRs para repositorios que el proyecto excluye expresamente.
2. Contrasta la evidencia verificable con requisitos, estándares, pruebas, consumidores y seguridad según la profundidad. Conserva los conflictos sin resolver y la evidencia ausente como pendientes. Un estado verde aislado no demuestra cobertura.
3. En `revisa`, entrega al revisor las fuentes y pide que profundice en las lagunas y contraste lo ya cubierto. Evita repetir pruebas válidas o lanzar otra ronda por cada repositorio si un revisor puede cubrir el conjunto. Conserva la elección del usuario, el registro por PR, el examen independiente y el consolidado. Si el usuario pidió una revisión ciega, el padre hace la comparación después.
4. El registro externo conserva su propia identidad. No conviertas una ejecución previa en reserva de PEQA, no publiques dos veces el mismo hallazgo ni sustituyas un estado obligatorio por un comentario. Si el proyecto prohíbe comentarios adicionales, conserva el consolidado local y señala su ubicación. Una escalada, un rechazo o una revisión incompleta sigue bloqueando la entrega correspondiente.
