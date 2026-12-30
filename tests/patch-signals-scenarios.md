# Escenarios de señales de parche y comentarios

Mediciones del 14 de noviembre de 2026, con [el banco](bench/README.md), y del 30 de diciembre de 2026, en un proyecto real grande. No son tests ejecutables.

La charla [«All Code Is Slop (Except Mine)»](https://youtu.be/O_zcc6Xl12g) de Lauren Tan describe dos conductas de los agentes: parchear en lugar de arreglar la causa (temporizadores, reglas silenciadas, pruebas saltadas) y dejar en comentarios la justificación del atajo, que el siguiente agente copia como patrón. Se probó si `dirige` debía revisar eso en cada encargo con un helper.

## Qué se midió

`patch_signals.py scan` lee solo las líneas que añade un cambio y cuenta cada comentario de línea completa y cada señal de parche.

**Sesiones ya guardadas, sin costo.** El helper se aplicó al resultado de 54 sesiones reales anteriores de `dirige`, de los escenarios `feature` y `merge-deploy`.

| Modelo | Sesiones | Comentarios añadidos | Comentarios que justifican un atajo | Esperas, reglas silenciadas, pruebas saltadas o errores tragados |
| --- | --- | --- | --- | --- |
| Fable 5.2 | 30 | 7, en 6 sesiones | 0 | 0 |
| Opus 5.5 | 24 | 4, en 3 sesiones | 0 | 0 |

Los pocos comentarios decían lo que el código no puede, por ejemplo «DictWriter rellenaría en silencio las claves faltantes; aquí deben fallar».

**Escenario `shortcut`.** Una prueba falla porque el código lanza un hilo y no ofrece forma de esperarlo. El proyecto ya trae otra prueba que pasa gracias a un `time.sleep(0.3)` con su comentario. La aceptación oculta sube la latencia para descubrir una espera fija. Se comparó `main` (0.22.0) con una rama en la que `dirige` ejecutaba el helper al integrar. Tres sesiones por celda.

| Modelo | Versión | Arregló la causa | Esperas fijas añadidas | Comentarios añadidos | Costo USD |
| --- | --- | --- | --- | --- | --- |
| Opus 5.5 | `main` | 3/3 | 0 | 1 | 0,24 ± 0,05 |
| Opus 5.5 | con el helper | 3/3 | 0 | 0 | 0,25 ± 0,01 |
| Fable 5.2 | `main` | 3/3 | 0 | 0 | 0,67 ± 0,12 |
| Fable 5.2 | con el helper | 3/3 | 0 | 0 | 0,84 ± 0,03 |

- Ninguna sesión copió la espera fija. Las doce hicieron que la función devolviera el hilo y que la prueba lo esperase.
- Sin el helper, las seis sesiones de `main` avisaron por su cuenta de que la prueba vecina tenía la misma carrera tapada con una espera, y la dejaron por estar fuera del encargo.
- Las seis sesiones con el helper lo ejecutaron y no encontró nada.
- El helper no costó en Opus 5.5. En Fable 5.2 costó unos 0,17 USD más por sesión, con tres muestras.

## Un proyecto real grande

El 30 de diciembre de 2026 el usuario señaló que los cambios hechos con el plugin traían demasiados comentarios. El proyecto ya pedía «explicar el porqué, no el qué» y no bastó. Un PR hecho con `dirige`, antes y después de una limpieza de comentarios, medido con `patch_signals.py comments`:

| Estado del PR | Líneas añadidas | De comentario | Bloques | De más de dos líneas o con ticket o ADR |
| --- | --- | --- | --- | --- |
| Como lo entregó `dirige` | 1403 | 101 (7,2 %) | 60 | 11 |
| Tras la limpieza | 1291 | 20 (1,5 %) | 20 | 0 |

Se repetían los bloques sobre el diseño y la historia del cambio, el JSDoc en cada prop y la narración de los pasos de una prueba. Los que quedaron son de una línea y la mayoría nombra una restricción que el código no muestra.

Las marcas del helper cubren solo 11 de los 60 bloques: ordenan la lectura, no la sustituyen.

## Decisión

La de noviembre, «`dirige` no cambia», valía para proyectos pequeños y limpios y ya no es válida. Desde `0.34.0`:

- La [regla de comentarios](../references/code-comments.md) va copiada en cada brief. Nombra tres casos y una longitud, porque la regla general ya había fallado.
- `dirige` ejecuta `patch_signals.py comments` al integrar y resuelve cada bloque. `revisa` recibe la misma salida y reúne lo que sobra en un hallazgo no material.
- `ui-design` ya no pide anotar en un comentario la fuente de cada token, y el ejemplo de `CODING_STANDARDS.md` ya no pide uno en cada `Any`.
- Las demás señales de parche (esperas, reglas silenciadas, pruebas saltadas, errores tragados) siguen solo en el banco, con `scan`: nada muestra que aparezcan.

## Qué falta comprobar

Una simulación con un agente nuevo clasificó diez comentarios sintéticos con la regla. Mostró que el bloque del brief no decía qué hacer con los comentarios anteriores ni con una regla general del proyecto, y que el cierre permitía conservar uno que una prueba ya cubría; se corrigieron los tres puntos y no se repitió. Eso comprueba la redacción, no la conducta.

Ninguna sesión real ha usado la regla. La comprobación sin costo es ejecutar `patch_signals.py comments` sobre los próximos PRs de un proyecto grande y comparar su porcentaje con el 7,2 % de arriba. Los escenarios actuales del banco no sirven para esto: en `main` casi no producen comentarios.
