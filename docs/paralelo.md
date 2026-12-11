# Evaluaciones secuenciales y paralelas

Implementa RF-07. El mismo conjunto de trabajos, cada uno con índice y semilla,
se ejecuta primero secuencialmente y después mediante `ProcessPoolExecutor`.
Los resultados conservan el orden de los trabajos, no el orden de finalización.

## Ejecutar

```powershell
uv run python -m planificador.paralelo --tamano pequeno --evaluaciones 4 --procesos 2 --semilla 2026
uv run python -m planificador.paralelo --tamano mediano --evaluaciones 4 --procesos 2 --semilla 2026
uv run python -m planificador.paralelo --tamano grande --evaluaciones 4 --procesos 2 --semilla 2026
uv run python -m pytest tests/test_paralelo.py -q
```

`--detalle` incluye valores y fallos de cada evaluación. El JSON de salida se
puede guardar en UTF-8 con `--salida` para registrar mediciones reales:

```powershell
python -m planificador.paralelo --tamano mediano --detalle --salida resultado_mediano.json
```

La generación de datos queda fuera del tiempo medido. El tiempo de cada modalidad
incluye sus evaluaciones y copias; el paralelo incluye además el inicio y cierre
de los procesos y la transferencia de datos. Se usa `perf_counter`.
Las mediciones del informe, con repeticiones y 2, 4 y 8 procesos, están en
[resultados_experimentales.md](resultados_experimentales.md).

## Desde el menú

La opción **Procesamiento paralelo** de `python -m planificador` usa el escenario activo. Pide
qué evaluar (muestra aleatoria o genético completo), el número de evaluaciones, la cantidad de
procesos y la semilla, y ofrece ejecutar solo en secuencial, solo en paralelo o comparar. La
comparación muestra los tiempos, las evaluaciones, la equivalencia de los resultados, la
aceleración y una observación sobre la sobrecarga. Ver [consola.md](consola.md).

## Comparar sobre un escenario elegido

Por defecto, la CLI genera el escenario con `--tamano` y `--semilla`. Con `--escenario` usa
uno guardado, y con `--evaluador genetico` ejecuta el algoritmo genético completo en cada
evaluación, con el horizonte del escenario:

```powershell
uv run python -m planificador.paralelo --escenario datos/escenario_ejemplo.json --evaluador genetico --generaciones 20 --evaluaciones 4 --procesos 2
```

Para que la comparación sea válida, ambas modalidades reciben el mismo escenario, las
mismas semillas (derivadas de `--semilla`), los mismos parámetros y el mismo horizonte.
Los resultados incluyen el diagnóstico completo y deben coincidir entre procesos: el orden
de las incidencias no depende de la semilla de hash de cada proceso.

**Interpretar la aceleración:** es `tiempo_secuencial / tiempo_paralelo`. Con pocas
evaluaciones o un escenario pequeño, el costo de crear procesos y copiar los datos supera
la ganancia y el resultado es menor que 1 (desaceleración). Mejora cuando cada evaluación
es costosa (genético en un escenario mediano o grande) y hay más evaluaciones que procesos.
Una sola medición no basta: para un experimento hay que repetirla e informar la variabilidad.

## Evaluador de muestra

`evaluar_muestra` construye una planificación aleatoria y calcula costos,
retrasos y violaciones utilizando el motor de reglas. Puede contener conflictos:
no es el algoritmo inicial ni el genético, y no se presenta como un optimizador.
Es una carga muy ligera, útil para mostrar la sobrecarga de crear procesos. El resultado
completo, incluidas asignaciones, se compara entre modos.

## Integrar otro evaluador

```python
from planificador.paralelo import ConfiguracionParalela, comparar_ejecuciones
from planificador.paralelo.simulacion import evaluar_muestra

def main():
    comparacion = comparar_ejecuciones(
        escenario,
        ConfiguracionParalela(evaluaciones=4, procesos=2, semilla=2026),
        evaluar_muestra,
    )
    print(comparacion.resumen())

if __name__ == "__main__":
    main()
```

El ejemplo asume un escenario cargado por el llamador. Para evaluar otra función,
definirla al nivel superior de un módulo con firma `(escenario, semilla)`.
No pasar lambdas ni funciones anidadas a los procesos. El retorno debe ser
serializable y comparable; excluir tiempos y otros datos no deterministas.
Usar el protector `if __name__ == "__main__"` en el punto de entrada es necesario
para `spawn`, especialmente en Windows. El módulo ya utiliza esa protección.

Cada evaluación recibe una copia de los datos. Los errores de evaluación o
transferencia se registran en lugar de anunciar éxito. Si hay fallos o resultados
diferentes, no se informa aceleración válida. En la CLI esto termina con código 1.
Dos resultados fallidos pueden coincidir, pero no constituyen un experimento exitoso.

La aceleración es `tiempo_secuencial / tiempo_paralelo`. Una razón menor que 1
indica desaceleración. El costo de crear procesos, copiar y transferir datos puede
superar el beneficio del paralelismo, especialmente en escenarios pequeños.
