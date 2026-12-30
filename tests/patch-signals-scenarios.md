# Escenarios de señales de parche y comentarios

Medición del 14 de noviembre de 2026 con [el banco](bench/README.md). No son tests ejecutables.

La charla [«All Code Is Slop (Except Mine)»](https://youtu.be/O_zcc6Xl12g) de Lauren Tan describe dos conductas de los agentes: parchear en lugar de arreglar la causa (temporizadores, reglas silenciadas, pruebas saltadas) y dejar en comentarios la justificación del atajo, que el siguiente agente copia como patrón. Se probó si `dirige` debía revisar eso en cada encargo con un helper.

## Qué se midió

[`patch_signals.py scan`](../scripts/patch_signals.py) lee solo las líneas que añade un cambio y cuenta cada comentario de línea completa y cada señal de parche.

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

## Decisión revisada para 0.34.0

La medición de noviembre justificaba dejar el helper en el banco para aquellos proyectos pequeños. En un proyecto real grande, un cambio hecho con `dirige` sí acumuló cabeceras con la historia del cambio, JSDoc que repetía tipos y narración de pruebas. También había advertencias útiles sobre carreras. Contar líneas localiza trabajo para revisar, pero no permite decidir cuáles sobran ni atribuir a `dirige` otros cambios del proyecto.

Ahora [la prohibición de añadir comentarios salvo necesidad excepcional](../references/coding-standards.md#comentarios-en-el-código) llega al autor, a cada hijo y al revisor. El modo `comments` ayuda a recorrer diffs repartidos entre archivos o leídos por partes. El banco conserva `scan` para las demás señales. No se midió el efecto de este cambio sobre la conducta ni el costo en sesiones nuevas.

## Casos sintéticos para comprobar las instrucciones

| Situación | Resultado esperado |
| --- | --- |
| El padre implementa sin estándar local. Un hijo recibe otra tarea sin historial. | Ambos aplican la prohibición antes de escribir. Las decisiones del encargo van al informe. |
| Un componente lleva una cabecera histórica, JSDoc por propiedad y una explicación útil de una carrera que una prueba puede reproducir. | Se eliminan los tres tipos de comentario y se protege el comportamiento con la prueba. |
| Una restricción externa imposible de expresar o comprobar localmente evita una pérdida irreversible de datos. | Se admite la advertencia mínima y se justifica la excepción en el informe. |
| La prueba anuncia cada clic y el proyecto exige documentar la API pública en el código. | Se retira la narración y se conserva solo la documentación exigida. |
| Una revisión directa encuentra un solo comentario prescindible sin estándar local. | En `lite` y `deep` se exigen cambios por incumplimiento de requisitos. El criterio de estándares sigue sin aplicar. |
| El mapa se truncó o el PR solo está disponible como diff. | Se revisan manualmente las partes sin cubrir, incluidos los comentarios al final de línea. El código previo y los cambios ajenos quedan fuera. |
