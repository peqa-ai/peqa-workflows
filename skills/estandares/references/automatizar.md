# Automatizar reglas

Una regla escrita depende de que alguien la lea y la recuerde. Una comprobación automática falla sola, en la sesión y en el CI. Cada regla que una herramienta puede comprobar de forma determinista es candidata a dejar de revisarse a mano.

## Qué herramienta para qué regla

| La regla trata de | Mecanismo habitual |
| --- | --- |
| Tipos: `any`, funciones sin anotar, nulos | El sistema de tipos en modo estricto: `strict` y `noImplicitAny` en TypeScript, `@typescript-eslint/no-explicit-any`; mypy o pyright estrictos en Python. |
| Un patrón prohibido: `print`, argumentos mutables por defecto, una API retirada | Una regla del linter que ya usa el proyecto (ruff, ESLint, Biome) o una regla propia de `no-restricted-syntax` o Semgrep. |
| Qué módulo puede importar a cuál | `no-restricted-imports`, dependency-cruiser o import-linter. |
| Formato | El formateador del proyecto. |
| Comportamiento: un formato de error, un contrato entre servicios | Una prueba: de contrato, de esquema o un snapshot del formato. |

Prefiere una herramienta que el proyecto ya tiene. Una dependencia nueva se justifica en la propuesta.

## Proponer

Cada propuesta nombra la regla, la herramienta y el cambio de configuración, y cuántos incumplimientos existen hoy. Para contarlos, ejecuta la herramienta con la regla activada sin escribir archivos, si el proyecto lo permite; si no, dilo. Indica también si esa comprobación corre en el CI de cada PR: una regla que solo corre en local se salta sin que nadie lo vea, y [garantías del entorno](../../../references/environment-guarantees.md) explica cómo comprobarlo.

Cambiar la configuración de un linter puede romper el CI de todos. Propón el cambio en el informe y aplícalo solo si el usuario lo aprueba; si hay incumplimientos existentes, en un PR propio que los corrija o los excluya de forma explícita.

Cuando la comprobación ya corre, la regla del estándar lleva `(automatizada: <herramienta> <regla>)` y `revisa` deja de revisarla a mano mientras esa comprobación pase.
