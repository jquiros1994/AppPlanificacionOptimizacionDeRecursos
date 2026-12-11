# Arquitectura

## Módulos

```
                         interfaz  (menú de consola, RF-11)
                             |
      +-----------+----------+-----------+--------------+
      |           |          |           |              |
 algoritmos    paralelo   funcional  persistencia   escenarios
      |           |          |           |              |
      +-----------+----------+-----------+--------------+
                             |
                          reglas   (motor declarativo, RF-03)
                             |
                          dominio  (entidades y validadores)
```

El diagrama resume las capas. La tabla indica las dependencias reales.

| Módulo | Responsabilidad | Usa en tiempo de ejecución |
|---|---|---|
| `dominio` | `Recurso`, `Actividad`, `Escenario`, `Asignacion`, `Planificacion`, `Intervalo`, enums, excepciones y validadores | Ningún otro módulo |
| `reglas` | `Regla` (abstracta), una clase por restricción, `MotorReglas` y `ResultadoValidacion` | `dominio` |
| `funcional` | Métricas con funciones puras y sus versiones imperativas | `dominio`, `escenarios` (solo su demostración) |
| `escenarios` | Generador reproducible | `dominio` |
| `algoritmos` | Decodificador, aptitud, greedy, genético y comparación | `dominio`, `reglas`, `funcional` |
| `persistencia` | JSON de escenarios e historial de ejecuciones | `dominio`, `reglas`, `escenarios`, `algoritmos` |
| `paralelo` | Evaluaciones secuenciales y con procesos | `dominio`, `reglas`, `funcional` |
| `interfaz` | Menús, formularios y formato de consola | Todos los anteriores |
| `experimentos` | Corridas de calidad y rendimiento para los resultados | `algoritmos`, `paralelo`, `persistencia`, `escenarios`, `funcional` |

Los comandos `__main__.py` de `algoritmos` y `paralelo` también usan `persistencia` para
leer escenarios guardados. `algoritmos/comparacion.py` la nombra solo en anotaciones de tipos.

Las reglas y los algoritmos no dependen de la interfaz: la consola recibe la entrada y la
salida como funciones y solo llama a los demás módulos.

## Flujo de una ejecución

```
generador o archivo JSON
        |
        v
 EscenarioGuardado (escenario, horizonte, nombre, metadatos)
        |
        v
 AlgoritmoBase / AlgoritmoGenetico
        |  Decodificador: orden de actividades -> asignaciones válidas
        |  MotorReglas: veredicto FACTIBLE / NO FACTIBLE
        |  EvaluadorAptitud: costo, retraso, pendientes y aptitud
        v
 RegistroEjecucion (E001...) -> historial JSON -> comparación (RF-09)
```

## Paradigmas y dónde se observan

| Paradigma | Dónde | Qué se observa |
|---|---|---|
| Imperativo | `algoritmos/decodificador.py`, `algoritmo_genetico.py` | Bucles con estado local: ocupación de recursos, generaciones y mejor individuo |
| Orientado a objetos | `dominio`, `reglas`, `interfaz` | Entidades con invariantes; `Regla` abstracta y polimorfismo; composición en `AlgoritmoGenetico` |
| Funcional | `funcional/metricas.py` | `map`, `filter`, `reduce`, funciones puras y equivalencia con versiones imperativas |
| Declarativo (reglas) | `reglas` | Cada restricción es una regla independiente que declara cuándo hay una incidencia; el motor las aplica sin conocer su contenido |
| Paralelo | `paralelo/evaluaciones.py` | `ProcessPoolExecutor` con `spawn`, sin estado mutable compartido |

## Decisiones de diseño

- **Un solo veredicto.** Todos los algoritmos, la comparación y la persistencia usan
  `MotorReglas.validar`. Ver [reglas.md](reglas.md).
- **Entidades que no admiten datos inválidos.** Validan al crearse y al asignar un
  atributo; si el valor se rechaza, el anterior se conserva.
- **Edición atómica.** `Escenario` valida sobre una copia, incluidos los ciclos de
  dependencias, y solo entonces aplica el cambio.
- **Reproducibilidad.** Toda aleatoriedad usa un `Random` con semilla propia. El orden de
  los identificadores nunca depende del orden de iteración de un conjunto.
- **Historial autocontenido.** Cada ejecución guarda una copia del escenario y su huella
  SHA-256, así que se puede reabrir y comparar aunque el escenario cambie.
- **Escritura atómica.** Se escribe en un archivo temporal y se reemplaza el destino.

## Extender el sistema

| Para agregar | Se hace |
|---|---|
| Una restricción | Crear una subclase de `Regla` e invocar `motor.agregar_regla(...)` |
| Un criterio de orden | Añadirlo a `CRITERIOS_ORDEN` y a `AlgoritmoBase.orden` |
| Un evaluador paralelo | Definir una función de módulo `(escenario, semilla)` |
