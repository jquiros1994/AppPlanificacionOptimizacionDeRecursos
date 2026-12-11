# Resultados experimentales

> **Estado:** los resultados de calidad están completos y se midieron con el equipo
> conectado a la corriente (1-12-2026). **Falta medir el rendimiento (sección 7).** El primer
> intento se descartó: el equipo se suspendió durante la corrida (una medición registró
> 257.412 s) y los tiempos de repeticiones iguales diferían hasta un 50 %. Por eso el programa
> ahora detecta suspensiones, descarta y repite las mediciones afectadas y se niega a medir
> con batería.

## 1. Cómo repetirlos

```powershell
uv sync
uv run python -m planificador.experimentos --solo calidad
uv run python -m planificador.experimentos --solo rendimiento
uv run python -m planificador.experimentos.informe
```

Los datos crudos quedan en `datos/resultados/`:

| Archivo | Contenido |
|---|---|
| `calidad.csv` | Una fila por ejecución, con parámetros, semilla, huella del escenario y métricas |
| `evolucion.csv` | Mejor, promedio y peor aptitud por generación |
| `paralelo.csv` | Una fila por medición secuencial o paralela |
| `entorno_*.json` | Fecha, sistema, Python, energía, commit y comando |

La tabla siguiente describe las corridas incluidas. «Commit base» es la versión de los
algoritmos usada; el módulo `experimentos`, que solo los invoca y mide, se agregó encima.

<!-- tabla:entorno -->
| Experimento | Inicio | Sistema | Python | Procesadores lógicos | Energía | Commit base |
|---|---|---|---|---|---|---|
| Calidad | 2026-12-01 21:55:56 | Windows-11-10.0.26300-SP0 | 3.14.4 | 14 | corriente | 5124b96 |
<!-- /tabla -->

Equipo: Intel Core Ultra 7 155U (12 núcleos, 14 procesadores lógicos), 15,5 GB de memoria,
Windows 11 Home.

## 2. Diseño

| Elemento | Valor |
|---|---|
| Escenarios | Pequeño (20 actividades, 5 recursos), mediano (100, 20) y grande (500, 50), generados con semilla 2026 |
| Horizonte | 5 jornadas, del 2026-11-02 08:00 al 2026-11-06 17:00 |
| Parámetros comunes | Población 30, 50 generaciones, paciencia 15, cruce 0,9, mutación 0,02, elitismo 2, torneo 3 |
| Semillas del genético | 2026, 2027, 2028, 2029 y 2030 |
| Línea base | Algoritmo inicial por prioridad y por fecha límite |
| Variables medidas | Asignadas, prioridad pendiente, costo, retraso, retraso ponderado, factibilidad, generaciones y tiempo |
| Sensibilidad | 20 × 25 y 40 × 80 en pequeño y mediano |

**Prioridad pendiente** es la suma de las prioridades (1 a 4) de las actividades sin asignar.
**Retraso ponderado** es la suma de horas de retraso multiplicadas por la prioridad. Son las
dos magnitudes que la aptitud penaliza con más peso (ver [genetico.md](genetico.md)).

El escenario es fijo por tamaño; las semillas varían solo el azar del genético. Los valores
con «±» son media y desviación estándar muestral de las cinco semillas. El algoritmo inicial
es determinista; su tiempo es la mediana de cinco repeticiones.

## 3. Calidad con parámetros comunes

<!-- tabla:calidad -->
| Escenario | Algoritmo | Asignadas | Prioridad pendiente | Costo (₡) | Retraso (h) | Retraso ponderado | Tiempo (s) |
|---|---|---|---|---|---|---|---|
| Pequeño | Inicial (prioridad) | 18 | 6 | 71.000 | 94,25 | 258,75 | 0,001 |
| Pequeño | Inicial (fecha límite) | 18 | 6 | 71.000 | 73,25 | 216,75 | 0,001 |
| Pequeño | Genético (n = 5) | 18 ± 0 | 6 ± 0 | 71.000 ± 0 | 73,25 ± 0,00 | 216,75 ± 0,00 | 0,168 ± 0,024 |
| Mediano | Inicial (prioridad) | 83 | 48 | 444.250 | 550,75 | 1.283,25 | 0,003 |
| Mediano | Inicial (fecha límite) | 83 | 48 | 464.750 | 547,25 | 1.278,75 | 0,002 |
| Mediano | Genético (n = 5) | 83 ± 0 | 48 ± 0 | 436.600 ± 15.351 | 525,95 ± 0,45 | 1.258,65 ± 0,89 | 4,914 ± 0,424 |
| Grande | Inicial (prioridad) | 353 | 387 | 2.798.250 | 2.560,50 | 6.009,00 | 0,018 |
| Grande | Inicial (fecha límite) | 360 | 370 | 2.907.750 | 2.552,00 | 6.622,00 | 0,024 |
| Grande | Genético (n = 5) | 362 ± 1 | 363 ± 3 | 3.234.750 ± 212.825 | 2.881,90 ± 66,93 | 7.254,15 ± 388,92 | 42,904 ± 2,095 |
<!-- /tabla -->

Las 41 ejecuciones registradas terminaron **factibles, sin conflictos duros**.

### Por semilla

<!-- tabla:semillas -->
| Escenario | Semilla | Asignadas | Prioridad pendiente | Costo (₡) | Retraso (h) | Generaciones | Parada | Veredicto frente al inicial | Factible |
|---|---|---|---|---|---|---|---|---|---|
| Pequeño | 2026 | 18 | 6 | 71.000 | 73,25 | 19 | sin mejora | mejoró | sí |
| Pequeño | 2027 | 18 | 6 | 71.000 | 73,25 | 18 | sin mejora | mejoró | sí |
| Pequeño | 2028 | 18 | 6 | 71.000 | 73,25 | 17 | sin mejora | mejoró | sí |
| Pequeño | 2029 | 18 | 6 | 71.000 | 73,25 | 18 | sin mejora | mejoró | sí |
| Pequeño | 2030 | 18 | 6 | 71.000 | 73,25 | 16 | sin mejora | mejoró | sí |
| Mediano | 2026 | 83 | 48 | 432.250 | 525,75 | 50 | generaciones maximas | mejoró | sí |
| Mediano | 2027 | 83 | 48 | 417.500 | 526,75 | 50 | generaciones maximas | mejoró | sí |
| Mediano | 2028 | 83 | 48 | 434.250 | 525,75 | 50 | generaciones maximas | mejoró | sí |
| Mediano | 2029 | 83 | 48 | 460.000 | 525,75 | 50 | generaciones maximas | intercambio | sí |
| Mediano | 2030 | 83 | 48 | 439.000 | 525,75 | 50 | generaciones maximas | mejoró | sí |
| Grande | 2026 | 362 | 362 | 3.495.000 | 2.885,25 | 50 | generaciones maximas | intercambio | sí |
| Grande | 2027 | 362 | 364 | 3.123.250 | 2.961,75 | 50 | generaciones maximas | intercambio | sí |
| Grande | 2028 | 364 | 359 | 3.377.250 | 2.856,75 | 50 | generaciones maximas | intercambio | sí |
| Grande | 2029 | 362 | 367 | 2.950.750 | 2.785,00 | 50 | generaciones maximas | intercambio | sí |
| Grande | 2030 | 362 | 361 | 3.227.500 | 2.920,75 | 50 | generaciones maximas | intercambio | sí |
<!-- /tabla -->

El veredicto compara con el inicial por prioridad, según [comparacion.md](comparacion.md):
«intercambio» significa que unas métricas mejoran y otras empeoran.

## 4. Mismas actividades

Para separar el efecto de planificar mejor del de asignar más, la tabla compara costo y
retraso solo sobre las actividades que asignan a la vez el inicial por prioridad y el genético.

<!-- tabla:comun -->
| Escenario | Actividades comunes | Costo inicial (₡) | Costo genético (₡) | Retraso inicial (h) | Retraso genético (h) |
|---|---|---|---|---|---|
| Pequeño | 18,0 ± 0,0 | 71.000 ± 0 | 71.000 ± 0 | 94,25 ± 0,00 | 73,25 ± 0,00 |
| Mediano | 83,0 ± 0,0 | 444.250 ± 0 | 436.600 ± 15.351 | 550,75 ± 0,00 | 525,95 ± 0,45 |
| Grande | 351,6 ± 1,1 | 2.770.850 ± 21.347 | 3.135.800 ± 200.697 | 2.525,70 ± 29,41 | 2.465,00 ± 87,32 |
<!-- /tabla -->

## 5. Efecto de los parámetros

<!-- tabla:sensibilidad -->
| Escenario | Población × generaciones | Asignadas | Costo (₡) | Retraso (h) | Generaciones ejecutadas | Tiempo (s) |
|---|---|---|---|---|---|---|
| Pequeño | 20 × 25 | 18,0 ± 0,0 | 71.000 ± 0 | 73,25 ± 0,00 | 21,6 ± 3,8 | 0,21 ± 0,07 |
| Pequeño | 30 × 50 | 18,0 ± 0,0 | 71.000 ± 0 | 73,25 ± 0,00 | 17,6 ± 1,1 | 0,17 ± 0,02 |
| Pequeño | 40 × 80 | 18,0 ± 0,0 | 71.000 ± 0 | 73,25 ± 0,00 | 17,4 ± 1,5 | 0,44 ± 0,18 |
| Mediano | 20 × 25 | 83,0 ± 0,0 | 471.500 ± 32.899 | 525,95 ± 0,45 | 25,0 ± 0,0 | 1,64 ± 0,29 |
| Mediano | 30 × 50 | 83,0 ± 0,0 | 436.600 ± 15.351 | 525,95 ± 0,45 | 50,0 ± 0,0 | 4,91 ± 0,42 |
| Mediano | 40 × 80 | 83,0 ± 0,0 | 438.450 ± 4.262 | 525,75 ± 0,00 | 74,6 ± 12,1 | 10,94 ± 1,82 |
<!-- /tabla -->

## 6. Configuraciones registradas en `Resultados.xlsx`

<!-- tabla:excel -->
| Escenario | Población × generaciones | Algoritmo | Asignadas / pendientes | Costo (₡) | Retraso (h) |
|---|---|---|---|---|---|
| Pequeño | 30 × 50 | Inicial | 18 / 2 | 71.000 | 94,25 |
| Pequeño | 30 × 50 | Genético | 18 / 2 | 71.000 | 73,25 |
| Mediano | 40 × 80 | Inicial | 83 / 17 | 444.250 | 550,75 |
| Mediano | 40 × 80 | Genético | 83 / 17 | 434.750 | 525,75 |
<!-- /tabla -->

Las cifras coinciden con las registradas antes de las correcciones y están fijadas en
`tests/test_regresion.py`.

## 7. Secuencial frente a paralelo

**Pendiente de medir.** Diseño: ocho evaluaciones independientes con las mismas semillas,
ejecutadas en secuencial y con 2, 4 y 8 procesos, con dos cargas: la muestra aleatoria (muy
ligera) y el genético completo con los parámetros comunes. Se hacen cinco repeticiones en el
pequeño y el mediano y tres en el grande. La aceleración de cada repetición es
`tiempo secuencial / tiempo paralelo` medido en esa misma repetición; se informa su mediana y
la eficiencia es la aceleración dividida entre la cantidad de procesos.

Una medición es **válida** solo si no hubo suspensiones del equipo (un hilo vigilante mide
las pausas anómalas), el equipo tuvo corriente al empezar y al terminar y, en el secuencial,
el tiempo de pared es coherente con el de CPU. Si alguna medición de una repetición no es
válida, la repetición se rehace hasta tres veces. Las mediciones descartadas se conservan en
`paralelo.csv` con su motivo. Con menos de dos mediciones válidas, la tabla indica «no
concluyente».

<!-- tabla:paralelo -->
<!-- /tabla -->

## 8. Análisis de la calidad

### Pequeño

El genético llega con las cinco semillas al mismo plan en sus métricas: ₡71.000 y 73,25 h,
frente a 94,25 h del inicial por prioridad. **El inicial ordenado por fecha límite obtiene
exactamente ese costo, ese retraso y esa aptitud** en alrededor de un milisegundo. En este
escenario, la mejora de 21 horas se debe al criterio de orden y no requiere optimización
evolutiva. Las búsquedas se detienen por paciencia y encuentran su mejor valor en las
primeras cuatro generaciones.

### Mediano

La cobertura no cambia (83 asignadas en todos los casos). El genético reduce el retraso de
550,75 h a 525,95 h de media (−4,5 %), por debajo también del inicial por fecha límite
(547,25 h). El costo medio baja a ₡436.600 (−1,7 %), pero varía entre semillas: de ₡417.500
a ₡460.000, y con la semilla 2029 sube respecto al inicial. El retraso casi no varía y el
costo sí, porque la aptitud valora una hora de retraso ponderado como la hora del recurso
más caro (₡8.500 en este escenario), de modo que el retraso domina la búsqueda.

### Grande

El genético asigna 362 actividades de media frente a 353 del inicial por prioridad y reduce
la prioridad pendiente de 387 a 363. A cambio, el costo sube de ₡2.798.250 a ₡3.234.750
(+15,6 %), el retraso de 2.560,5 h a 2.881,9 h (+12,6 %) y el retraso ponderado un 20,7 %.
Las cinco semillas resultan en **intercambio**: no es una mejora global.

El inicial por fecha límite asigna 360 actividades con prioridad pendiente 370, costo
₡2.907.750 (+3,9 %) y 2.552 h de retraso, en menos de una décima de segundo. El genético
cumple mejor su objetivo (menor prioridad pendiente), pero obtiene dos actividades más que
esa heurística con un costo un 11 % mayor.

Sobre las actividades comunes, el genético cuesta un 13,2 % más: el sobrecosto no se explica
solo por las actividades adicionales. El retraso en ese conjunto baja un 2,4 %, una
diferencia menor que la desviación entre semillas. Una explicación probable, que no se
comprobó por separado, es que las preferencias aleatorias de los cromosomas eligen recursos
más caros que la elección «más barato primero» del inicial, y que 50 generaciones no bastan
para optimizar un término que pesa mucho menos que la cobertura.

### Parámetros

En el pequeño no tienen efecto en la calidad. En el mediano, el retraso se estabiliza en
todas las configuraciones, mientras el costo depende del presupuesto de búsqueda: con
20 × 25 la media (₡471.500) es **peor** que la del inicial (₡444.250); con 30 × 50 baja a
₡436.600 y con 40 × 80 la media es similar (₡438.450) pero mucho más estable.

En mediano y grande, las ejecuciones con parámetros comunes todavía mejoraban en las últimas
diez generaciones y terminaron por el máximo, no por paciencia: no se puede afirmar que
hayan convergido.

## 9. Limitaciones

- Un solo escenario por tamaño (semilla 2026): los resultados no se generalizan a otras
  distribuciones de datos.
- Cinco semillas permiten describir la variabilidad, no realizar pruebas estadísticas.
- Los datos son sintéticos; el generador incluye a propósito actividades imposibles de
  asignar (una de cada diez pide una habilidad inexistente).
- No se conoce el óptimo de ningún escenario, así que no se mide la distancia a él.
- La aptitud ordena primero la prioridad pendiente; otra ponderación daría otros planes.
