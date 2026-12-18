# Mantener PEQA workflows

Estas reglas aplican al desarrollo de este plugin. El comportamiento de cada skill vive en su `SKILL.md` y en las referencias que enlaza.

## Nombres y distribución

- Los skills usan nombres en minúsculas separados por guiones, sin repetir el prefijo del plugin `peqa-workflows`. Ejemplos: `dirige`, `memoria-guardar`, `memoria-extraer`.
- La carpeta `skills/<nombre>/` y el campo `name` de `SKILL.md` deben coincidir. Mantén el mismo nombre en invocaciones, enlaces, diagramas y `skills/<nombre>/agents/openai.yaml`; su `default_prompt` referencia `$<nombre>`.
- Al renombrar, actualiza también los consumidores de scripts y los ejemplos de instalación. Evita registrar entradas duplicadas como aliases. Explica los cambios de comandos en el README.
- Conserva nombre, versión y licencia coherentes en los tres manifiestos del plugin. Aumenta la versión cuando cambie el paquete instalable; un cambio de nombres de skills en la serie `0.x` aumenta la versión menor. Un PR que solo toca `.peqa/memoria` no cambia los skills y no sube la versión.
- El prefijo de skills no determina las rutas de datos. Conserva `.peqa/memoria`, `.peqa-stack/memoria` y el registro de revisiones; cambiar esos contratos requiere una migración explícita.

## Escribir skills

- Mantén cada entrada pequeña: cuándo aplica, qué debe lograr y los límites que cambian sus decisiones. Lleva los detalles condicionales a referencias enlazadas y las reglas compartidas a una sola fuente.
- Diseña para cualquier persona y proyecto. Resuelve rutas, cuentas y recursos desde el entorno de uso. Los ejemplos usan datos sintéticos; las memorias pertenecen al proyecto elegido.
- El soporte se limita a T3 Code, Orca, Codex y Claude Code. Antes de cambiar preguntas, delegación o selección de modelos, lee [herramientas del entorno](references/runtime-tools.md). Para mensajería entre sesiones, lee [coordinación](skills/dirige/references/coordination.md). Usa capacidades reales y respeta las reglas del host.
- Los estándares de código de los proyectos siguen [su convención](references/coding-standards.md), que `dirige`, `revisa` y `estandares` comparten; cambia el formato o el helper `coding_standards.py` ahí, en un solo lugar.
- Al modificar la revisión, conserva los límites y la elección de modelo de [revisa](skills/revisa/SKILL.md) y aplica [pruebas y blast radius](skills/revisa/references/validation.md). Al modificar preguntas, conserva el presupuesto de [idea](skills/idea/SKILL.md). El padre sigue siendo responsable de integrar y decidir.
- El informe de review usa [la plantilla consolidada](skills/revisa/references/report.md) y [seguridad por alcance](skills/revisa/references/security.md). Mantén evidencia, vigencia de fuentes y límites de atribución; una recomendación de IA no es una aprobación humana.
- Para cambios que abarquen servicios como submódulos, sigue [el workflow del repositorio padre](references/submodules.md): reconoce los hijos, coordina desde la raíz elegida y crea los PRs de abajo hacia arriba. Para memoria de esa arquitectura, usa [el contexto del conjunto y la procedencia por repositorio](references/project-memory.md#repositorios-con-submódulos).
- Escribe cada regla como una frase normal con su motivo, sin mayúsculas ni negritas de presión: el motivo dice también dónde no aplica. Lo que una herramienta puede comprobar va en un helper, un hook o el CI, no en una frase. Al cambiar de modelo, revisa qué instrucciones ya no hacen falta.
- Un skill pide una conducta; no la garantiza. Cuando una regla proteja una acción irreversible, indica qué la sostiene fuera del prompt según [garantías del entorno](references/environment-guarantees.md) y deja la decisión de configurarla al usuario.
- Añade scripts o agentes reutilizables cuando resuelvan una necesidad concreta. Los helpers actuales usan la biblioteca estándar de Python; justifica cualquier dependencia nueva.
- Mantén [los validadores](references/checks-and-hooks.md) utilizables sin hooks; Codex usa avisos y ejecución directa. Los hooks no disparan agentes, pruebas o memoria automáticamente. El [registro de uso](references/usage.md) requiere opt-in por proyecto y no incluye contenido privado. Prueba sesiones concurrentes, límites, falta de capacidades y entradas inválidas cuando cambies estos helpers.
- Escribe instrucciones propias. Cita las fuentes de los contratos y conserva las atribuciones y licencias de cualquier material reutilizado.

## Documentar y comprobar

- Usa español en la documentación para personas. El README explica el uso con ejemplos y diagramas Mermaid que aclaren relaciones o decisiones; enlaza los detalles en lugar de repetirlos.
- Al tocar nombres, empaquetado, un helper o su ruta, ejecuta `python3 -m unittest discover -s tests -v`. La suite incluye frontmatter, metadatos de interfaz, enlaces relativos y manifiestos, y el CI la repite en cada PR. Conserva la política de invocación existente salvo un cambio solicitado.
- Para instrucciones, comprueba escenarios que puedan cambiar de comportamiento. Las simulaciones pulen la redacción; para decidir si una frase cambia la conducta o el costo, compara sesiones reales con [el banco de medición](tests/bench/README.md), que gasta dinero: acuerda antes cuántas sesiones. Para cambiar la `description` de un skill, mide con [los evals de activación](tests/evals/triggering/README.md) y elige por holdout. Distingue validación estática, simulaciones y pruebas entre sesiones reales al informar resultados.
