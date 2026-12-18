---
name: estandares
description: Use when a repository needs its CODING_STANDARDS.md created or updated from its stack (a parent repo with submodules included), when human review comments should become standards rules (a retro), or when standards rules should move into linters or types.
---

# PEQA estandares

Mantiene el `CODING_STANDARDS.md` de cada repositorio: las reglas con las que `dirige` implementa y `revisa` revisa. El formato, la tabla de enrutamiento del padre y la forma de resolver qué estándar rige cada ruta están en [estándares de código](../../references/coding-standards.md); esa es la fuente única y este skill la aplica.

Cada regla nace de una fuente: la configuración del proyecto, una convención que el código ya sigue, un documento existente, una decisión del usuario o un comentario de revisión humana. Una regla sin fuente es una opinión y no entra. Nada se escribe sin que el usuario apruebe el texto.

Consulta el estado del [registro opcional de uso](../../references/usage.md) sin activarlo. Si el usuario ya lo habilitó y el entorno permite escribir, registra esta invocación con su ID y resultado.

## Elegir el modo

- **Crear o actualizar**: el repositorio no tiene estándar, el stack cambió o el usuario pide revisarlo.
- **Retro**: hay comentarios de una revisión humana (un PR, una conversación) y se quiere que no haga falta repetirlos. Sigue [retro](references/retro.md).

Los dos terminan proponiendo qué reglas pasar a una comprobación automática, según [automatizar](references/automatizar.md).

## Crear o actualizar

1. **Mapa.** Identifica la raíz elegida y ejecuta `python3 <plugin>/scripts/coding_standards.py resolve --repo <raíz>`. Si hay submódulos, lee [trabajo desde el repositorio padre](../../references/submodules.md): cada hijo inicializado tiene su propio archivo y el padre el suyo. Un hijo ausente se declara pendiente; inicialízalo solo si el encargo lo pide.
2. **Inventario por repositorio.** Lee el stack donde vive: manifiestos y lockfiles, configuración de linters, formateadores y tipos, CI, `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING` y el estándar actual si existe. Lee después una muestra del código de cada capa (rutas, modelos, servicios, pruebas, componentes) y anota las convenciones que se repiten, con dos o tres archivos de ejemplo por convención. Termina cuando cada capa del stack tiene sus convenciones anotadas o una nota de que no muestra ninguna estable.
3. **Borrador.** Escribe las reglas según [el formato](../../references/coding-standards.md#formato): una por viñeta, con su porqué y la etiqueta `(automatizada: …)` si una herramienta configurada ya la comprueba. Al actualizar, conserva los títulos de sección y las reglas vigentes, y anota en la propuesta, no en el archivo, qué reglas añades, cambias o retiras y por qué. Corrige una etiqueta `(automatizada: …)` que no corresponda a lo que la herramienta comprueba. Lo que exige una decisión (dos convenciones en conflicto en el código, una práctica sin precedente) va como pregunta, no como regla.
4. **Padre.** Si la raíz tiene submódulos, su archivo lleva `## Reglas comunes`, solo con lo que vale para todos los hijos (contratos entre servicios, seguridad, datos compartidos), y `## Enrutamiento`, con una fila por hijo y por carpeta con reglas propias. Prepara también la línea del `AGENTS.md` del padre que manda leer el estándar del hijo antes de editarlo, y la del `AGENTS.md` de cada hijo que apunta al suyo.
5. **Aprobación.** Pregunta con [la interfaz de preguntas](../../references/runtime-tools.md#preguntas-al-usuario) por cada archivo que cambia, incluidos los `AGENTS.md`, en el mínimo de rondas que admita la interfaz y con una respuesta por archivo: **Escribir**, **Editar** o **Descartar**. Cada pregunta nombra el archivo, si es nuevo o actualiza otro, cuántas reglas añade, cambia o retira, y lleva el texto completo o el diff en la vista previa, o justo antes en la conversación si no cabe. Incluye en la misma ronda las decisiones abiertas del paso 3 y las comprobaciones automáticas propuestas. Un archivo sin cambios no se pregunta; el informe dice que está al día. Si nadie puede responder, entrega los borradores sin escribir.
6. **Escribir y comprobar.** Escribe solo lo aprobado y ejecuta `resolve` otra vez: `state` no debe quedar en `unknown` por un archivo escrito y `problems` no debe traer `ROUTE_TARGET_MISSING`, `SUBMODULE_NOT_ROUTED`, `ROUTING_TABLE_MISSING` ni `AGENTS_POINTER_MISSING` en los repositorios escritos. Declara los que queden y por qué.
7. **PR.** Todo cambio termina en un PR contra la rama principal, como en [`dirige`](../dirige/SKILL.md): rama de trabajo, commit y push a esa rama en el mismo paso. El push directo a la rama principal queda fuera; lo impide la protección de esa rama, según [garantías del entorno](../../references/environment-guarantees.md). Con submódulos, los PRs de los hijos van primero y el del padre al final, según [el orden de PRs](../../references/submodules.md#crear-prs-desde-los-hijos-hacia-el-padre). Si faltan remoto, `gh` o permiso de push, deja los cambios sin commit y dilo. El merge lo decide el usuario.

## Informe

Por repositorio: archivo escrito o propuesto, reglas añadidas, cambiadas y retiradas con su fuente, decisiones que quedaron abiertas, problemas de `resolve` pendientes, las propuestas de automatización y la URL del PR o el motivo por el que no hay PR.
