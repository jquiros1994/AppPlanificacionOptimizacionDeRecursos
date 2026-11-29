# Comparación de algoritmos y detalle por actividad

Implementa RF-09 y la tabla de resultados de RF-04.

## Ejecutar

```powershell
uv run python -m planificador.algoritmos --tamano mediano --poblacion 40 --generaciones 80
uv run python -m planificador.algoritmos --escenario datos/escenario_ejemplo.json --detalle
uv run python -m planificador.algoritmos --tamano pequeno --criterio fecha_limite
```

La salida muestra el escenario, los parámetros, los tiempos, la tabla comparativa, la
interpretación y la evolución por generación. Con `--detalle` agrega la tabla por
actividad de cada algoritmo. `--json` y `--salida archivo.json` incluyen además la
comparación y las tablas.

## Tabla comparativa

Lado a lado «Inicial / Genético / Diferencia / %», con un resultado por fila:

| Métrica | Cómo se juzga |
|---|---|
| Factible | Que sea factible mejora; que no lo sea empeora |
| Actividades asignadas | Más es mejor |
| Actividades pendientes | Menos es mejor |
| Costo acumulado | Menos es mejor |
| Horas de retraso | Menos es mejor |
| Recursos utilizados | Informativa |
| Utilización media | Informativa (horas asignadas / horas disponibles × capacidad, promediada) |
| Violaciones de reglas, y una fila por regla | Menos es mejor |
| Tiempo de cómputo | Informativa |
| Aptitud | Menos es mejor |

La diferencia es *segunda − primera*. El porcentaje se muestra `n/d` cuando la base es
cero. En la tabla, el tiempo no lleva porcentaje, porque no es comparable entre métodos.

## Interpretación

El resultado global es uno de: **mejoró**, **empeoró**, **intercambio**, **sin cambios**
o **no válida**. Se decide con cuatro métricas: factibilidad, actividades asignadas,
costo y horas de retraso (y las violaciones).

- Si una solución tiene conflictos duros y la otra no, esa es peor, aunque cueste menos.
- Si mejora algunas métricas sin empeorar ninguna: **mejoró**. Al revés: **empeoró**.
- Si mejora unas y empeora otras: **intercambio**. El texto dice cuáles, por ejemplo
  «reduce el costo en 10,000.00 (10.00 %) … A cambio empeora en: asigna 70 actividades
  en vez de 90». Nunca se declara que una solución sea globalmente mejor solo por su costo.
- La aptitud no decide el resultado: pondera esas mismas métricas y se informa aparte.

Ejemplo real (escenario grande, valores por defecto): el genético asigna 9 actividades más
y reduce el retraso, pero el costo sube 25 %. El resultado es *intercambio*.

## Validez de la comparación

Dos ejecuciones son comparables si usaron los mismos datos y el mismo horizonte. Se
comprueba con la huella SHA-256 del escenario que guarda cada ejecución
(ver [persistencia.md](persistencia.md)). Si no coinciden, el resultado es *no válida*,
se muestra una advertencia y ninguna fila se califica. Editar un solo costo cambia la huella.

## Uso desde Python

```python
from planificador.algoritmos.comparacion import comparar, como_texto, metricas_de_registro
from planificador.persistencia import RepositorioEjecuciones

historial = RepositorioEjecuciones()
a, b = historial.abrir("E001"), historial.abrir("E002")      # o registros recién creados
comparacion = comparar(metricas_de_registro(a, "Inicial"), metricas_de_registro(b, "Genético"))
print(como_texto(comparacion))
comparacion.a_dict()                                          # serializable
```

## Detalle por actividad (RF-04)

`registro.tabla_actividades()` devuelve una fila por asignación con recursos, inicio,
fin, costo, horas de retraso y estado, y una fila por cada actividad pendiente sin
asignar, con su motivo. Solo aparecen las actividades que el algoritmo debía planificar.

## Criterio de orden del algoritmo inicial

`--criterio` elige el orden del algoritmo inicial. En ambos, los empates se resuelven por ID.

| Criterio | Orden |
|---|---|
| `prioridad` (por defecto) | Prioridad descendente, fecha límite e ID |
| `fecha_limite` | Fecha límite, prioridad descendente e ID |

El genético parte de la solución inicial con ese mismo criterio, así que nunca es peor que ella.
