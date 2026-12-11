# Planificador de Recursos (SC-250)

Sistema Inteligente de Planificación y Optimización de Recursos. Proyecto final grupal
del curso Paradigmas de Programación (Universidad Fidélitas).

El sistema administra recursos y actividades, valida restricciones con un motor de
reglas, construye planes con un algoritmo greedy, los optimiza con un algoritmo genético
propio y compara la ejecución secuencial con la paralela. Integra programación
imperativa, orientada a objetos, funcional, declarativa (motor de reglas) y paralela.

## Estado del proyecto

| Requisito | Estado | Dónde |
|---|---|---|
| Modelo de dominio y validaciones (RF-01, RF-02) | ✅ Entidades validadas, edición atómica, ciclos detectados | `planificador/dominio` |
| Motor de reglas (RF-03) | ✅ Veredicto FACTIBLE / NO FACTIBLE, diagnóstico con IDs e intervalos | `planificador/reglas` |
| Algoritmo inicial (RF-04) | ✅ Greedy determinista, criterio elegible, tabla por actividad | `planificador/algoritmos` |
| Algoritmo genético (RF-05) | ✅ | `planificador/algoritmos` |
| Análisis funcional (RF-06) | ✅ | `planificador/funcional` |
| Secuencial frente a paralelo (RF-07) | ✅ | `planificador/paralelo` |
| Escenarios (RF-08) | ✅ Generar, cargar y guardar (JSON) | `planificador/escenarios`, `planificador/persistencia` |
| Comparación de algoritmos (RF-09) | ✅ Tabla completa, interpretación y validez por huella | `planificador/algoritmos/comparacion.py` |
| Persistencia (RF-10) | ✅ Historial E001…: guardar, abrir sin recalcular, exportar, eliminar, ejecutar de nuevo | `planificador/persistencia` |
| Menú integrado (RF-11) | ✅ `python -m planificador`: recorre todos los requisitos | `planificador/interfaz` |

El programa se usa desde el menú (ver [Uso](#uso)); cada módulo conserva además su propio
comando de demostración. Las decisiones tomadas y el orden de trabajo están en
[Plan_Correcciones_SC250.md](Plan_Correcciones_SC250.md).

## Documentación

| Documento | Contenido |
|---|---|
| [arquitectura.md](docs/arquitectura.md) | Módulos, dependencias, flujo y paradigmas |
| [reglas.md](docs/reglas.md) | Restricciones, códigos de incidencia y cómo agregar reglas |
| [genetico.md](docs/genetico.md) | Algoritmo inicial, genético y fórmula de aptitud |
| [funcional.md](docs/funcional.md) | Análisis funcional |
| [paralelo.md](docs/paralelo.md) | Secuencial frente a paralelo |
| [escenarios.md](docs/escenarios.md) | Generador de escenarios |
| [persistencia.md](docs/persistencia.md) | Formato JSON e historial |
| [comparacion.md](docs/comparacion.md) | Comparación de ejecuciones |
| [consola.md](docs/consola.md) | Menú y demostración |
| [resultados_experimentales.md](docs/resultados_experimentales.md) | Experimentos y cómo repetirlos |
| [evidencia_pruebas.md](docs/evidencia_pruebas.md) | Resultado de las pruebas en Python 3.14 y 3.12 |
| [articulo_cientifico.pdf](docs/articulo_cientifico.pdf) | Artículo (borrador); el texto se edita en `docs/articulo/articulo.md` |

## Requisitos

- Python 3.12 o superior. El equipo desarrolla con 3.14 (`.python-version`).
- [uv](https://docs.astral.sh/uv/) (recomendado) o pip.

## Instalación

Con uv:

```powershell
uv sync
```

Con pip:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

`requirements.txt` se genera desde `uv.lock`. Si cambian las dependencias, regenerarlo con:

```powershell
uv export --format requirements-txt --no-hashes --no-emit-project -o requirements.txt
```

## Pruebas

```powershell
uv run pytest                              # todas (con pip: python -m pytest, o pytest)
uv run python -m pytest                    # igual, si Windows bloquea el ejecutable pytest.exe
uv run pytest -m "not lento"               # omite las de varios segundos
uv run --isolated --python 3.12 pytest     # compatibilidad con Python 3.12
uv run pytest tests/test_validacion.py     # un archivo
```

| Archivo | Qué cubre |
|---|---|
| `test_validacion_dominio.py`, `test_recurso.py`, `test_actividad.py`, `test_escenario.py`, `test_intervalo.py` | Entidades, valores inválidos, edición y ciclos |
| `test_motor_reglas.py`, `test_validacion.py` | Reglas, veredicto único y ejemplos del enunciado |
| `test_genetico.py` | Decodificador, aptitud, operadores y ciclo evolutivo |
| `test_regresion.py` | Cifras de `Resultados.xlsx`: deben mantenerse salvo cambio intencional |
| `test_funcional.py`, `test_paralelo.py`, `test_generador_escenarios.py` | RF-06, RF-07 y RF-08 |
| `test_comparacion.py` | Comparación (RF-09), tabla por actividad, criterio de orden, tiempos y evaluador paralelo |
| `test_persistencia.py` | Guardar y cargar, archivos dañados o alterados, escritura atómica e historial |
| `test_consola.py` | Menú, entradas inválidas, cancelaciones y la secuencia de demostración |
| `test_experimentos.py`, `test_rendimiento.py` | Datos y tablas del informe; equivalencia de las optimizaciones |

## Uso

Todos los comandos se ejecutan desde la raíz del repositorio. Con pip, cambie
`uv run python` por `python`. En el tamaño se escribe `pequeno`, sin ñ.

### Menú principal

```powershell
uv run python -m planificador
```

Un solo menú da acceso a escenarios, recursos, actividades, los dos algoritmos, la validación,
la comparación, el análisis funcional, el paralelismo y el historial. Los datos se validan al
ingresarlos y los errores no cierran el programa. Cada ejecución se guarda con su ID y se puede
reabrir después sin recalcular.

Demostración mínima: **Escenarios** > Cargar > `datos/escenario_ejemplo.json`, luego **Ejecutar
algoritmo inicial**, **Optimización genética** (Enter acepta los valores por defecto) y
**Comparación de resultados** con `E001` y `E002`. Guía completa en [docs/consola.md](docs/consola.md).

### Comandos independientes

Cada módulo también se puede ejecutar por separado, como demostración:

### Escenarios (RF-08)

```powershell
uv run python -m planificador.escenarios --tamano mediano --semilla 2026
```

Genera 20/5, 100/20 o 500/50 actividades y recursos, de forma reproducible por semilla.
Detalles en [docs/escenarios.md](docs/escenarios.md).

### Guardar y cargar escenarios y ejecuciones (RF-08, RF-10)

Lo normal es usarlo desde el menú (**Escenarios** e **Historial**). También se puede
usar desde Python; `datos/escenario_ejemplo.json` es un escenario listo para cargar:

```python
from planificador.persistencia import cargar_escenario, RepositorioEjecuciones
activo = cargar_escenario("datos/escenario_ejemplo.json")
RepositorioEjecuciones().listar()     # historial en datos/ejecuciones/
```

Formato, validaciones y ejemplos completos en [docs/persistencia.md](docs/persistencia.md).

### Algoritmo inicial y genético (RF-04, RF-05)

```powershell
uv run python -m planificador.algoritmos --tamano pequeno --detalle
uv run python -m planificador.algoritmos --tamano mediano --poblacion 40 --generaciones 80 --semilla 2026
uv run python -m planificador.algoritmos --escenario datos/escenario_ejemplo.json --detalle
uv run python -m planificador.algoritmos --tamano pequeno --criterio fecha_limite
```

Muestra el plan inicial y el genético lado a lado, con la comparación de RF-09 (asignadas,
costo, retraso, recursos, utilización, violaciones, tiempo y aptitud), su interpretación y
la evolución. Con `--detalle`, la tabla por actividad. `--escenario` usa un escenario
guardado. Parámetros y fórmula de aptitud en [docs/genetico.md](docs/genetico.md);
comparación en [docs/comparacion.md](docs/comparacion.md).

### Análisis funcional (RF-06)

```powershell
uv run python -m planificador.funcional
```

Ver [docs/funcional.md](docs/funcional.md).

### Secuencial frente a paralelo (RF-07)

```powershell
uv run python -m planificador.paralelo --tamano mediano --evaluaciones 4 --procesos 2
uv run python -m planificador.paralelo --escenario datos/escenario_ejemplo.json --evaluador genetico
```

Ver [docs/paralelo.md](docs/paralelo.md). En escenarios pequeños, el paralelo suele ser más
lento por el costo de crear procesos: el resultado lo informa como desaceleración.

### Experimentos del informe

```powershell
uv run python -m planificador.experimentos            # calidad y rendimiento (cerca de una hora)
uv run python -m planificador.experimentos.informe    # actualiza las tablas del informe
```

Conecte el equipo a la corriente y no cierre la tapa: los tiempos dependen de ello. Mientras
corre, el programa pide a Windows que no suspenda el equipo.
Ver [docs/resultados_experimentales.md](docs/resultados_experimentales.md).

El artículo toma las tablas y figuras de esos datos:

```powershell
uv run --with reportlab python docs/articulo/generar.py
```

### Guardar la salida en un archivo

Use `--salida`, que escribe JSON en UTF-8:

```powershell
uv run python -m planificador.algoritmos --tamano mediano --salida resultado_genetico.json
uv run python -m planificador.paralelo --tamano mediano --detalle --salida resultado_paralelo.json
```

No redirija con `>`: en Windows PowerShell 5.1 el archivo queda en UTF-16, y con
`Out-File -Encoding utf8` queda con BOM. En ambos casos, otros programas pueden no leerlo.

## Criterios principales

- **Factibilidad:** un plan es FACTIBLE cuando no tiene conflictos duros (RF-03). Las
  actividades pendientes sin asignar y los retrasos se informan aparte y no lo invalidan.
  El motor de reglas emite el veredicto, y todos los algoritmos usan ese mismo resultado.
- **Restricciones duras:** referencias existentes, habilidades, recurso activo,
  disponibilidad completa, capacidad simultánea, cantidad de recursos, dependencias
  terminadas, inicio permitido e integridad (sin duplicados, con la duración exacta, sin
  reasignar actividades completadas o canceladas). La regla de horizonte es opcional.
- **Aptitud del genético:** costo + retraso ponderado por prioridad + penalizaciones.
  Asignar una actividad más siempre mejora la aptitud, y un plan con conflictos nunca
  supera a uno válido (ver [docs/genetico.md](docs/genetico.md)).
- **Validación de datos:** las entidades rechazan los valores inválidos al crearse y al
  modificarse. Editar a través de `Escenario` valida sobre una copia y no deja cambios
  parciales.

## Estructura

```
planificador/
  dominio/       entidades, enums, excepciones y validadores
  reglas/        motor de reglas, una clase por restricción
  algoritmos/    greedy, genético, decodificador y aptitud
  funcional/     métricas con funciones puras y comparación imperativa
  paralelo/      evaluaciones secuenciales y paralelas
  escenarios/    generador reproducible
  persistencia/  escenarios e historial de ejecuciones en JSON
  interfaz/      menú de consola
  experimentos/  corridas de calidad y rendimiento para el informe
tests/           pruebas automatizadas (pytest)
docs/            documentación por módulo
datos/           escenario de ejemplo (los datos de trabajo no se versionan)
```

## Flujo de trabajo del equipo

- Una rama por tarea (`feature/...`, `docs/...`) y un PR a `main` con al menos una revisión.
- Antes de pedir revisión: `uv run pytest` y `uv run --isolated --python 3.12 pytest`.
- Si cambia una cifra de `tests/test_regresion.py`, explicarlo en el PR.
