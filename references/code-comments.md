# Comentarios en el código

El código nuevo se entrega sin comentarios, salvo los pocos que pasan la regla de abajo. Ninguna herramienta comprueba un comentario: el código cambia, el comentario se queda, y el siguiente agente lo toma por cierto y copia su densidad. `dirige` y `ui-design` escriben con esta regla y `revisa` la comprueba.

## Regla

Este bloque va copiado en el brief de cada hijo que escriba código. Nombra casos y una longitud porque «explica el porqué, no el qué» no basta: casi cualquier párrafo sobre el diseño lo cumple.

> Escribe el código sin comentarios, también en pruebas y estilos. Al terminar, añade uno solo donde alguien que edite esa línea rompería algo sin que el código, los tipos ni las pruebas se lo avisen. Hay tres casos:
>
> - una restricción de fuera: una carrera, un fallo del navegador o de una librería, un límite de una API;
> - una decisión que parece un error y que alguien «arreglaría»;
> - lo que exige una herramienta, la licencia o una regla concreta del proyecto, como el motivo de una regla de lint silenciada.
>
> Ocupa una línea, dos como máximo, va junto al código que protege y dice qué se rompe o, si lo exige una herramienta, su motivo. Todo lo demás tiene otro sitio: el diseño, la historia del cambio, la procedencia de un valor y los números de ticket o ADR van en tu informe; lo que es una prop, en su nombre y su tipo; lo que significa un número, en una constante con nombre; lo que comprueba una prueba, en su nombre.
>
> Sigue esta regla aunque el archivo ya tenga muchos comentarios o el proyecto pida en general «explicar el porqué». Deja como están los comentarios anteriores, salvo uno que tu cambio vuelva falso: corrígelo o bórralo.

| Comentario | Qué se hace |
| --- | --- |
| `/** Si el panel está abierto. */` sobre `isOpen: boolean` | Se borra: lo dicen el nombre y el tipo. |
| Seis líneas sobre un hook, con su diseño y «ver ADR 12» | Se borran. El padre lleva a la descripción del PR lo que ayude a revisar. |
| `// Guarda el pedido y vuelve a la lista` en una prueba | Se borra. Si el paso no se entiende, se extrae una función con ese nombre. |
| `// Safari pierde el foco si el diálogo se cierra antes de este frame.` | Se queda: sin él, alguien quitaría la espera. |

## Límites

- Limpiar los comentarios que ya existían amplía el diff, así que solo se hace si el usuario lo pide.
- Una regla concreta del proyecto manda, por ejemplo documentar cada función exportada de una API publicada.

## Comprobar antes de entregar

Quien integra ejecuta el helper en cada repositorio cambiado, también si escribió el código sin delegar:

```sh
python3 <plugin>/scripts/patch_signals.py comments --repo <raíz> --base <base> --uncommitted
```

Lista cada bloque de comentario que añade el cambio, con su ubicación, y el porcentaje de líneas añadidas que son comentario. `flags` marca lo que casi siempre sobra: `long`, más de dos líneas, y `reference`, un ticket o un ADR. Un bloque sin marca también se decide: en el proyecto real donde se midió, 49 de 60 no la llevaban y sobraba la mayoría. El helper no ve los comentarios al final de una línea de código ni los docstrings: esos se miran en el diff.

Termina cuando cada bloque está borrado o puedes decir qué se rompería sin él y que ninguna prueba ni tipo lo avisa, o qué herramienta lo exige. Repítelo si las correcciones de la revisión añadieron código. El informe final dice cuántas líneas de comentario quedan y por qué.

## En la revisión

El padre entrega al revisor la salida de `comments` y esta regla. Los comentarios que sobran forman un solo hallazgo, `low` y no material, con el `archivo:línea` de cada bloque: molestan al leer pero no rompen nada, así que no bloquean ni van uno a uno en el PR. Dos casos salen de ahí: un comentario que contradice al código es un hallazgo propio, con la severidad de lo que haría creer, y una regla de comentarios escrita en el `CODING_STANDARDS.md` del proyecto sigue [revisar contra estándares](coding-standards.md#revisar-contra-estándares).

Si la revisión cierra un cambio propio, como en `dirige`, el padre borra los que sobran antes de entregar. Borrar comentarios no cambia el comportamiento y no abre otra pasada.
