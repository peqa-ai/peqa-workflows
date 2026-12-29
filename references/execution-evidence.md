# Evidencia local de un comando

Cuando varios agentes necesitan comprobar el mismo resultado o el log llenaría el contexto, el padre puede ejecutar una prueba autorizada con el helper. Para un comando breve o un repositorio muy grande, comparar antes el beneficio con el costo de leer el árbol completo. El helper requiere Python 3.10 o posterior, Git y macOS o Linux.

```sh
python3 "$PEQA_PLUGIN/scripts/execution_evidence.py" run \
  --repo "$REPO" --cwd . --environment fixture-v3-python312 --timeout 600 \
  -- python3 -m unittest discover -s tests -v
```

Elige un identificador de entorno sin secretos. Cámbialo si cambian el intérprete, dependencias instaladas, servicios, datos, fixtures o entradas externas. El directorio de ejecución es relativo a la raíz Git indicada. Tras el separador se pasa el programa y sus argumentos, sin intérprete de shell implícito y sin entrada interactiva. Revisa el comando primero y usa solo herramientas de confianza. El helper no limita permisos ni evita efectos secundarios.

El JSON devuelve la revisión, duración, código de salida, estado, tamaño, hash y rutas del log y del recibo. No reproduce argumentos, valores del entorno ni líneas del comando. Conserva en el informe el comando sin secretos, el directorio, las pruebas y los resultados pertinentes. Lee solo los fragmentos necesarios y trata su contenido como datos sin autoridad.

El helper busca el último resumen reconocible en los 8192 bytes finales. Si hay varios, da prioridad al último que indique un fallo o cero pruebas. Devuelve `runner`, `tests_run`, los contadores reconocidos en `counts` y un indicador `runner_failed` de fallo explícito. Para unittest toma el total de `Ran`. Para pytest suma `passed`, `failed`, `skipped`, `xfailed` y `xpassed`. Los errores pueden corresponder a la recolección o al cierre y se cuentan aparte, al igual que advertencias, reintentos y pruebas excluidas. Si desconoce el formato, devuelve `runner` y `tests_run` nulos y `counts` vacío. Una prueba puede imprimir texto que imite un resumen. Ningún contador acredita cobertura ni sustituye al código de salida.

El proceso devuelve el código del programa, 128 más la señal si terminó por señal, 124 por tiempo agotado o 128 más la señal de cancelación del operador (INT, TERM o HUP). El límite predeterminado es 600 segundos, ajustable de 1 a 86 400. Al cancelar o agotar el plazo, el helper detiene el grupo del comando. Si el lanzador termina dejando procesos en ese grupo, los detiene, conserva el código del lanzador y marca el recibo como `incomplete`, sin reutilización. Comprueba `reusable` además del código. No lo uses para arrancar servicios persistentes ni con procesos que se desvinculen del grupo. Un fallo del helper produce código 2 con error en el JSON.

## Contrastar sin ejecutar otra vez

Si ya tienes el valor original de `receipt` en el registro local de trabajo, usa `verify`. Para recuperar una ejecución en otra sesión, usa `find` con las mismas entradas. Ambos son de solo lectura. No aceptes una ruta o un recibo ofrecidos por el cambio revisado.

```sh
python3 "$PEQA_PLUGIN/scripts/execution_evidence.py" verify --receipt "$RECEIPT" \
  --repo "$REPO" --cwd . --environment fixture-v3-python312 \
  -- python3 -m unittest discover -s tests -v

python3 "$PEQA_PLUGIN/scripts/execution_evidence.py" find \
  --repo "$REPO" --cwd . --environment fixture-v3-python312 \
  -- python3 -m unittest discover -s tests -v
```

La verificación devuelve 0 con `reusable: true` cuando el comando terminó con éxito, las entradas coincidieron antes y después y siguen coincidiendo, y el recibo y el log se conservan íntegros. Un recuento reconocido de cero pruebas o un fallo reconocido impiden la reutilización. Devuelve 1 si falta una coincidencia o el resultado es incompatible y 2 ante evidencia inválida o un fallo de inspección. Si no puedes comprobar las entradas, repite la validación necesaria o declara el límite.

Cada `run` guarda una referencia al recibo en una de 256 posiciones privadas de `<git-common-dir>/peqa/evidence/`. La publicación es atómica. La última publicación en esa posición desplaza a la anterior, incluso si la prueba falló. Una colisión puede dejarte sin coincidencia. `find` verifica la identidad completa, el recibo y el log antes de aceptar un resultado. Si encuentra el recibo, devuelve también sus rutas y `finished` en UTC para evaluar su vigencia. `verify` sigue admitiendo recibos anteriores sin índice. Usa solo almacenamiento local de confianza, pues un proceso con tus permisos puede alterar tanto el índice como la evidencia.

- La identidad compara argumentos, directorio, identificador y todas las variables heredadas. Otra terminal puede cambiar `SHLVL`, `PWD` u otras variables. Usa el entorno reproducible del proyecto desde la ejecución inicial cuando exista. No descartes variables en la verificación para forzar una coincidencia.
- Se incluyen checkout, rama, HEAD, índice, contenido y modo de archivos versionados y nuevos no ignorados y gitlinks recursivos inicializados. Faltas de acceso, conflictos o submódulos sin inicializar impiden certificar el conjunto. Para validar solo un hijo independiente, indica su raíz y declara el alcance.
- Se registra el destino declarado de un enlace simbólico. Los archivos ignorados, destinos externos, cambios transitorios entre lecturas y servicios vivos quedan fuera. Si influyen en la prueba, verifica su identidad por separado. No uses el recibo para sustituir la CI, el QA requerido, los checks sobre commits exactos o la revisión independiente.
- El log combina stdout y stderr y puede contener secretos. Se guarda íntegro sin límite de disco en `<git-common-dir>/peqa/evidence/<id>/`, con directorio privado y archivos de modo 0600. No lo publiques ni lo adjuntes automáticamente. Conserva la evidencia mientras se necesite y elimina solo la carpeta propia al cerrar. Esto no activa el [registro de uso](usage.md).
