---
titulo: Planificación y optimización de recursos mediante un enfoque multiparadigma en Python
autores: [Nombre del autor 1], [Nombre del autor 2], [Nombre del autor 3]
afiliacion: Escuela de Ingeniería en Sistemas de Computación, Universidad Fidélitas
curso: SC-250 Paradigmas de Programación
correo: [correos de los autores]
---

*Resumen*—Se presenta un sistema de planificación de recursos que integra programación imperativa, orientada a objetos, funcional, declarativa basada en reglas y paralela. El sistema asigna recursos con capacidad, habilidades, disponibilidad y costo a actividades con prioridades, fechas límite y dependencias. Un motor de reglas independiente emite el veredicto de factibilidad de cualquier plan. Se implementaron un algoritmo inicial voraz y un algoritmo genético propio con codificación por lista de actividades, decodificador constructivo y aptitud con penalizaciones jerárquicas. Se evaluaron tres escenarios sintéticos de 20, 100 y 500 actividades con cinco semillas. Todos los planes fueron factibles. En el escenario pequeño, el algoritmo genético igualó, sin superarlo, a un algoritmo voraz ordenado por fecha límite. En el mediano redujo el retraso acumulado un 4,5 % respecto al inicial por prioridad, con igual cobertura. En el grande asignó en promedio nueve actividades más, a cambio de un 15,6 % más de costo y un 12,6 % más de retraso. Los resultados muestran que la calidad de una solución evolutiva depende de la función de aptitud y que una heurística bien elegida es una línea base exigente.

*Palabras clave*—planificación de recursos, algoritmos genéticos, paradigmas de programación, motor de reglas, programación funcional, procesamiento paralelo.

## Introducción

Las organizaciones que prestan servicios especializados deben decidir quién ejecuta cada actividad y cuándo. Cada recurso humano, equipo o unidad operativa tiene horarios, capacidades y costos distintos; cada actividad exige habilidades, puede depender de otras y tiene una prioridad y una fecha límite. Cuando esta planificación se hace de forma manual aparecen conflictos de horario, sobreasignaciones, costos innecesarios y retrasos.

El problema pertenece a la familia de la programación de proyectos con recursos limitados, cuya clasificación y métodos de solución se han estudiado ampliamente [4]. Los problemas de programación sujetos a restricciones de recursos son, en general, computacionalmente difíciles [3], por lo que en instancias medianas o grandes se recurre a heurísticas y metaheurísticas [5].

El proyecto que aquí se describe tiene un objetivo adicional al de producir buenos planes: usar distintos paradigmas de programación allí donde aportan claridad, y evaluar de forma reproducible la factibilidad, la calidad y el rendimiento de las soluciones.

### Objetivo general

Diseñar e implementar un sistema de planificación de recursos que integre programación imperativa, orientada a objetos, funcional, declarativa, algoritmos genéticos y procesamiento paralelo, y evaluarlo de forma reproducible.

### Objetivos específicos

- Modelar recursos, actividades, asignaciones y escenarios mediante abstracción, encapsulamiento y polimorfismo.
- Evaluar las restricciones operativas con un motor de reglas independiente y extensible.
- Implementar una heurística base y un algoritmo genético propio.
- Aplicar funciones puras y de orden superior para analizar los datos.
- Comparar el procesamiento secuencial y el paralelo mediante mediciones repetibles.

### Contribución y alcance

El sistema se desarrolló en Python 3.12 o superior, sin bibliotecas externas de optimización, con una interfaz de consola. Los datos de evaluación son sintéticos. El trabajo no pretende competir con métodos del estado del arte en instancias de referencia, sino mostrar decisiones de diseño, sus efectos medibles y sus límites.

## Marco teórico

### Paradigmas de programación

Un paradigma es un conjunto de conceptos para razonar sobre un programa, y distintos problemas se expresan mejor con distintos conceptos [10]. La programación imperativa describe una secuencia de cambios de estado. La orientada a objetos agrupa datos y comportamiento en objetos que protegen sus invariantes y permiten sustituir implementaciones mediante polimorfismo [12]. La funcional construye programas componiendo funciones sin efectos secundarios, lo que favorece la modularidad mediante funciones de orden superior y facilita el razonamiento [9], [11]. En el enfoque declarativo o lógico se separa qué condiciones deben cumplirse de cómo se controla su evaluación [14].

### Programación con recursos limitados

En la formulación clásica se programan actividades con precedencias que consumen recursos de capacidad limitada, buscando habitualmente minimizar la duración total [4]. Las heurísticas constructivas recorren las actividades según una regla de prioridad y ubican cada una en el primer instante factible. Las metaheurísticas exploran el espacio de órdenes posibles y usan un esquema constructivo para convertir cada orden en un calendario [5]. El problema de este trabajo difiere de la formulación clásica en que los recursos son individuales, tienen habilidades, ventanas de disponibilidad y costo, y la meta combina cobertura, costo y retraso.

### Algoritmos genéticos

Un algoritmo genético mantiene una población de soluciones codificadas y la modifica mediante selección, cruzamiento y mutación, de modo que las soluciones más aptas tienen más probabilidad de transmitir sus características [1], [2]. Cuando la codificación es una permutación, los operadores deben producir permutaciones válidas; el cruce de orden conserva un segmento de un progenitor y completa el resto en el orden del otro [7]. Una estrategia habitual ante problemas con interacciones fuertes entre variables es evaluar cada codificación después de decodificarla con conocimiento del dominio [7]. En programación de proyectos, la representación como lista de actividades ha dado resultados competitivos [6].

### Paralelismo

La aceleración de un programa paralelo se define como el cociente entre el tiempo secuencial y el paralelo. Si una fracción f del trabajo no puede paralelizarse, con p procesadores la aceleración está acotada por 1/(f + (1 − f)/p) [8]. A esa cota se suman los costos de crear procesos y de transferir datos. En CPython, las tareas intensivas en cálculo se distribuyen habitualmente en procesos independientes, mediante los módulos estándar de multiprocesamiento [13].

## Metodología

### Modelo del problema

Sea R el conjunto de recursos y A el de actividades. Un recurso r tiene una capacidad c_r ≥ 1, un conjunto de ventanas de disponibilidad W_r, un costo por hora h_r ≥ 0, un conjunto de habilidades S_r, un tipo y un estado activo o inactivo. Una actividad a tiene duración d_a > 0, prioridad p_a entre 1 (baja) y 4 (crítica), inicio permitido, fecha límite l_a, habilidades requeridas S_a, cantidad de recursos k_a ≥ 1, dependencias D_a y un estado.

Una asignación une una actividad con un conjunto de recursos y un intervalo semiabierto [t, t + d_a). Una planificación es un conjunto de asignaciones dentro de un horizonte.

### Restricciones y objetivo

Las restricciones duras son nueve: existencia de las referencias; habilidades compatibles; recurso activo; disponibilidad durante todo el intervalo; capacidad simultánea no excedida; cantidad exacta de recursos; dependencias terminadas antes del inicio; inicio no anterior al permitido; e integridad de la asignación (sin duplicados, con la duración exacta y sin reasignar actividades completadas o canceladas). Un plan es factible si no tiene ningún conflicto duro.

Dejar una actividad sin asignar no invalida el plan: se informa como pendiente. El retraso, definido como las horas entre l_a y el fin de la actividad cuando este es posterior, es una penalización y no una restricción. La Tabla {{ref:reglas}} relaciona cada restricción con los códigos que informa el sistema.

{{tabla:reglas|Restricciones duras y códigos de incidencia}}

Los intervalos son semiabiertos, así que una actividad que termina a las 10:00 no entra en conflicto con otra que empieza a esa hora. En la regla de capacidad se recorren en orden los inicios y finales de las asignaciones de cada recurso y se informa cada tramo en que las actividades simultáneas superan c_r. Por ejemplo, un recurso de capacidad uno ocupado de 08:00 a 12:00 y de 10:00 a 13:00 produce una incidencia con ambas actividades y el intervalo de 10:00 a 12:00.

Una dependencia completada se considera cumplida; una cancelada no terminará nunca, de modo que programar la actividad sucesora es un conflicto; en los demás casos la dependencia debe formar parte del mismo plan y terminar a tiempo.

### Procedimiento de desarrollo

El sistema se construyó en módulos con pruebas automatizadas. Antes de medir, se unificó el criterio de factibilidad en un solo componente, porque una versión anterior permitía que el algoritmo genético y el validador dieran veredictos distintos sobre el mismo plan. Las cifras de referencia se fijaron como pruebas de regresión, de modo que cualquier cambio posterior que las altere hace fallar la suite.

## Arquitectura y algoritmos

### Organización modular

La Fig. {{ref:arquitectura}} resume las capas. El dominio no depende de ningún otro módulo. Las reglas dependen solo del dominio. Los algoritmos usan las reglas y las métricas funcionales. La interfaz de consola invoca a los demás módulos, y ninguna regla ni algoritmo depende de ella.

{{figura:arquitectura|Capas del sistema. Las dependencias apuntan hacia abajo.}}

### Dominio orientado a objetos

Las entidades validan sus datos al crearse y al modificarse: un valor inválido, como una capacidad booleana, un costo no finito o una prioridad fuera de rango, se rechaza y se conserva el anterior. El escenario protege la integridad referencial: una edición se valida sobre una copia, incluida la ausencia de ciclos de dependencias, y solo entonces se aplica. La detección de ciclos es iterativa, por lo que no depende del límite de recursión.

### Motor de reglas

Cada restricción es una subclase de una clase abstracta con un único método, que recibe la planificación y el escenario y devuelve incidencias. El motor recorre su lista de reglas sin conocer su contenido y devuelve un resultado inmutable que separa conflictos duros, actividades pendientes y retrasos:

```
class Regla(ABC):
    @abstractmethod
    def evaluar(self, plan, escenario) -> list[Incidencia]: ...

class MotorReglas:
    def validar(self, plan, escenario) -> ResultadoValidacion:
        incidencias = [i for r in self.reglas
                       for i in r.evaluar(plan, escenario)]
        ...
```

Agregar una restricción consiste en escribir otra subclase y registrarla; la regla de horizonte de planificación se incorporó así. Cada incidencia incluye el código de la regla, los identificadores involucrados y, cuando corresponde, el intervalo exacto del conflicto. El veredicto de este motor es el único que usan los algoritmos, la comparación y la persistencia.

### Decodificador

Los dos algoritmos comparten un decodificador que transforma una secuencia de actividades en asignaciones. Procesa las actividades en el orden dado, pero pospone cada una hasta haber procesado sus dependencias, mediante una cola de prioridad. Para cada actividad prueba, en orden creciente, solo los instantes en que puede cambiar la factibilidad: el primer instante permitido, los inicios de ventanas de disponibilidad y los finales de asignaciones previas. En el primer instante con suficientes recursos activos, compatibles, disponibles y con capacidad libre, los asigna. Si no existe dentro del horizonte, la actividad queda pendiente con un motivo explícito. Por construcción, los planes decodificados cumplen las restricciones duras.

```
para cada actividad a, respetando dependencias:
  si alguna dependencia no tiene hora de fin:
    dejar a pendiente, con el motivo
  t0 = max(inicio permitido, fines de D_a)
  para cada instante t >= t0 donde algo cambia:
    si t + d_a supera el horizonte: salir
    L = recursos compatibles, disponibles
        y con capacidad libre en [t, t+d_a)
    si |L| >= k_a:
      rotar L según la preferencia del gen
      asignar los primeros k_a; siguiente a
  si no se asignó: dejar a pendiente
```

### Algoritmo inicial

El algoritmo inicial es voraz y determinista. Ordena las actividades pendientes por prioridad descendente, fecha límite e identificador, y elige siempre los recursos compatibles de menor costo. Se ofrece un segundo criterio: fecha límite, prioridad descendente e identificador.

### Algoritmo genético

*Representación.* Un cromosoma es una permutación de las actividades pendientes. Cada gen contiene la actividad y una preferencia, un entero que indica desde qué candidato, en la lista ordenada por costo, se empiezan a elegir los recursos. La posición del gen determina el turno de la actividad.

*Población inicial.* Incluye el cromosoma del algoritmo inicial por prioridad, y el resto son permutaciones y preferencias aleatorias.

*Operadores.* La selección es por torneo de tres individuos. El cruce de orden [7] se aplica con probabilidad 0,9 y cada gen conserva su preferencia. La mutación actúa por gen con probabilidad 0,02, intercambiando posiciones y cambiando preferencias. Los dos mejores individuos pasan sin cambios.

*Parada.* La búsqueda termina al alcanzar el máximo de generaciones o tras 15 generaciones sin mejora. Toda la aleatoriedad proviene de un generador con semilla propia.

*Factibilidad.* Los hijos siempre se decodifican, lo que actúa como mecanismo de reparación. Aun así, el motor de reglas valida cada individuo, y el resultado es el mejor individuo factible encontrado.

### Función de aptitud

Se minimiza

{{ecuacion|F = C + w Σ p_a r_a + P Σ p_u + Q |V|}}

donde C es el costo total; r_a, las horas de retraso de la actividad a; p_u, la prioridad de cada actividad pendiente u; V, el conjunto de conflictos duros, y w, el costo por hora del recurso más caro. Las penalizaciones son

{{ecuacion|P = N (C_max + 4 w R_max) + 1,     Q = P (4 N + 1)}}

donde N es la cantidad de actividades, C_max acota el costo de una actividad y R_max las horas de retraso posibles.

Con estas magnitudes, una unidad de prioridad pendiente cuesta más que el costo y el retraso ponderado de todas las actividades juntas, y un conflicto cuesta más que dejar todas las actividades pendientes. La aptitud ordena entonces las soluciones, en la práctica, de forma lexicográfica: primero por conflictos, después por prioridad pendiente y por último por costo más retraso ponderado. Esta formulación reemplazó a una anterior que acotaba la penalización con los valores de una sola actividad; con ella, existían casos en que dejar sin asignar una tarea de baja prioridad mejoraba la aptitud frente a asignarla y retrasar varias tareas críticas.

### Análisis funcional

Las métricas se implementan como funciones puras: filtrado con filter, agrupación por prioridad con reduce, transformación y suma de costos con map. Para tres operaciones (filtrar recursos activos, calcular el costo total y agrupar actividades por prioridad) existe además una versión imperativa independiente, y las pruebas verifican que ambas devuelven resultados equivalentes sin modificar las entradas.

### Procesamiento paralelo

Un conjunto de evaluaciones independientes, cada una con su semilla, se ejecuta primero de forma secuencial y luego con un grupo de procesos creados con el método spawn [13]. Cada evaluación recibe una copia del escenario, así que no hay estado mutable compartido. Los resultados se conservan en el orden de los trabajos; la aceleración solo se informa si no hubo fallos y los resultados de ambas modalidades son idénticos. Se exigió además que el orden de los identificadores en los diagnósticos no dependiera de la semilla de dispersión de cada proceso.

### Persistencia e interfaz

Los escenarios y las ejecuciones se guardan en JSON con versión de esquema y escritura atómica. Cada ejecución incluye parámetros, semillas, asignaciones, métricas, diagnóstico, evolución, una copia del escenario y su huella SHA-256, que permite advertir cuando se comparan ejecuciones sobre datos distintos. El menú de consola da acceso a todas las funciones y valida cada dato al ingresarlo.

## Diseño experimental

### Datos

Un generador reproducible crea tres escenarios con un horizonte de cinco jornadas (Tabla {{ref:escenarios}}). Los recursos tienen capacidades de uno a tres, una a tres habilidades de un catálogo de seis y ventanas diarias de cuatro, seis u ocho horas; algunos están inactivos. Las actividades duran entre media hora y tres horas, requieren uno o dos recursos y pueden depender de alguna de las diez anteriores. Una de cada diez exige deliberadamente una habilidad inexistente, por lo que no puede asignarse, ni tampoco las que dependen de ella.

{{tabla:escenarios|Escenarios generados con semilla 2026}}

### Variables y parámetros

Las variables independientes son el tamaño del escenario, el algoritmo, la semilla y los parámetros evolutivos. Las dependientes son las actividades asignadas, la prioridad pendiente (suma de prioridades sin asignar), el costo, el retraso total, el retraso ponderado, la factibilidad, las generaciones ejecutadas y el tiempo de cómputo.

Los tres tamaños usaron los mismos parámetros (Tabla {{ref:parametros}}), con cinco semillas sobre el mismo escenario de cada tamaño. Para estudiar la sensibilidad se añadieron las configuraciones 20 × 25 y 40 × 80 en los escenarios pequeño y mediano.

{{tabla:parametros|Parámetros del algoritmo genético}}

El algoritmo inicial, por ser determinista, se ejecutó cinco veces solo para medir su tiempo (se informa la mediana). Los demás valores se informan como media y desviación estándar muestral.

Para el rendimiento se definieron ocho evaluaciones independientes en secuencial y con 2, 4 y 8 procesos, con cinco repeticiones en los escenarios pequeño y mediano y tres en el grande, usando una carga ligera (plan aleatorio validado) y una pesada (algoritmo genético completo). Se informa la mediana de las aceleraciones de cada repetición. Una medición solo se acepta si no hubo suspensiones del equipo, si este tuvo corriente al empezar y al terminar y, en el secuencial, si el tiempo de pared es coherente con el de CPU; las demás se descartan y se repiten.

### Entorno y repetibilidad

Las mediciones se hicieron en un equipo con procesador Intel Core Ultra 7 155U (12 núcleos, 14 procesadores lógicos), 15,5 GB de memoria, Windows 11 y Python 3.14. Los tiempos se midieron con un reloj monotónico y excluyen la generación de datos. Todas las mediciones se hicieron con el equipo conectado a la corriente. Un primer intento de medir el rendimiento se descartó porque el equipo se suspendió durante la corrida; por eso se añadió la detección de suspensiones y el descarte descrito arriba. Los comandos, datos crudos y huellas de los escenarios están en el repositorio.

## Resultados

### Calidad de las soluciones

Las 41 ejecuciones produjeron planes factibles, sin conflictos duros. La Tabla {{ref:calidad}} compara el algoritmo inicial, con sus dos criterios, y el genético con los parámetros comunes.

{{tabla:calidad|Calidad con parámetros comunes (genético: media ± desviación de cinco semillas)}}

En el escenario pequeño las cinco semillas del genético alcanzaron 18 actividades asignadas, ₡71.000 y 73,25 h de retraso. Esos valores, y la misma aptitud, los obtiene el algoritmo inicial ordenado por fecha límite. Respecto al inicial por prioridad son 21 h menos de retraso con igual costo.

En el mediano todos los algoritmos asignaron 83 actividades. El genético obtuvo el menor retraso, 525,95 h de media, un 4,5 % menos que el inicial por prioridad. Su costo medio fue un 1,7 % menor, con una desviación de ₡15.351: cuatro semillas redujeron a la vez el costo y el retraso, y la semilla 2029 redujo el retraso a cambio de un costo mayor.

En el grande el genético asignó 362 actividades de media frente a 353 del inicial por prioridad y 360 del inicial por fecha límite. Frente al primero, el costo subió un 15,6 %, el retraso un 12,6 % y el retraso ponderado un 20,7 %. Las cinco comparaciones se clasificaron como intercambio.

### Comparación sobre las mismas actividades

Para separar el efecto de asignar más actividades, la Tabla {{ref:comun}} considera solo las que asignan a la vez el inicial por prioridad y el genético.

{{tabla:comun|Costo y retraso sobre las actividades comunes (media de cinco semillas)}}

En el grande, sobre unas 352 actividades comunes, el genético cuesta un 13,2 % más y retrasa un 2,4 % menos, una diferencia de retraso inferior a la desviación entre semillas.

### Convergencia

La Fig. {{ref:convergencia_mediano}} muestra, para el escenario mediano, el componente secundario de la aptitud (costo más retraso ponderado) del mejor individuo; la prioridad pendiente es allí constante. La Fig. {{ref:convergencia_grande}} muestra, para el grande, la prioridad pendiente del mejor individuo. En ambos casos las búsquedas seguían mejorando cuando alcanzaron el máximo de generaciones.

{{figura:convergencia_mediano|Mediano: costo más retraso ponderado del mejor individuo, por semilla.}}

{{figura:convergencia_grande|Grande: prioridad pendiente del mejor individuo, por semilla.}}

En el pequeño, todas las semillas encontraron su mejor solución en las cuatro primeras generaciones y se detuvieron por paciencia entre las generaciones 16 y 19.

### Sensibilidad a los parámetros

{{tabla:sensibilidad|Escenario mediano según población y generaciones (cinco semillas)}}

En el pequeño las tres configuraciones dieron el mismo resultado. En el mediano (Tabla {{ref:sensibilidad}}) el retraso se estabilizó en todas, mientras el costo dependió del presupuesto de búsqueda: con 20 × 25 la media fue peor que la del algoritmo inicial; con 40 × 80 la media fue similar a la de 30 × 50, con menor dispersión.

### Tiempo de cómputo

{{tabla:tiempos|Tiempo de cómputo en segundos}}

El algoritmo inicial responde en centésimas de segundo o menos. El genético requiere varios órdenes de magnitud más. El perfilado mostró que la mayor parte del tiempo se consume en la decodificación. Tres optimizaciones exactas del decodificador (descartar el cálculo de ocupación cuando la capacidad no puede alcanzarse, precalcular las ventanas y evitar crear objetos intermedios) redujeron, en una medición única por caso, el tiempo del escenario grande de 72 s a 56 s con 30 × 50, sin cambiar ningún resultado. Esa medición se hizo en condiciones distintas de las de la Tabla {{ref:tiempos}}, por lo que ambas cifras no son comparables entre sí.

### Rendimiento secuencial y paralelo

{{tabla:paralelo|Ejecución secuencial frente a paralela}}

{{figura:aceleracion|Aceleración del genético completo según la cantidad de procesos.}}

{{pendiente|Redactar el análisis de esta sección cuando existan las mediciones: aceleración y eficiencia por tamaño y procesos, equivalencia de resultados, sobrecarga en la carga ligera y relación con la cota de Amdahl.}}

### Verificación del sistema

La corrección se comprobó con pruebas automatizadas en dos versiones del intérprete, Python 3.12 y 3.14. Cubren datos inválidos y casos límite de las entidades, casos positivos y negativos de las restricciones, ejemplos de aceptación del enunciado del proyecto, la equivalencia entre las versiones funcionales e imperativas, la igualdad de resultados entre la ejecución secuencial y la paralela, la recuperación de ejecuciones guardadas, el rechazo de archivos dañados y el recorrido completo del menú con un guion de respuestas. Las cifras de referencia de los escenarios pequeño y mediano están fijadas como pruebas de regresión, y la optimización del cálculo de capacidad se contrasta con el cálculo directo en 3000 casos aleatorios.

Durante el desarrollo, la revisión contra el enunciado y la medición repetida revelaron defectos que una suite sin fallos no mostraba: veredictos de factibilidad distintos entre componentes, una penalización que podía premiar actividades sin asignar, un orden de identificadores que cambiaba entre procesos y una caché que alteraba los tiempos. Todos se corrigieron antes de medir.

## Discusión

### Heurística frente a búsqueda evolutiva

El resultado más importante para interpretar el trabajo es que la línea base cambia las conclusiones. Frente al inicial por prioridad, el genético parece aportar 21 h de mejora en el escenario pequeño; frente al inicial por fecha límite no aporta nada. En el grande, el criterio por fecha límite asigna 360 actividades frente a las 362 de media del genético, con un costo un 10 % menor que el de este y en una fracción mínima del tiempo. El genético cumple mejor su objetivo declarado, la prioridad pendiente (363 frente a 370), pero la ventaja es pequeña respecto a su costo computacional. El mediano es el caso donde la búsqueda evolutiva mejora de forma clara el retraso respecto a ambas heurísticas.

Una mejora natural es incluir en la población inicial las soluciones de ambos criterios. No se aplicó para no modificar el algoritmo después de medirlo.

### Efecto de la función de aptitud

La jerarquía de penalizaciones cumple su propósito: nunca favorece dejar actividades sin asignar ni acepta conflictos. Sus consecuencias, sin embargo, se aprecian en los resultados. En el grande, cualquier reducción de la prioridad pendiente justifica cualquier aumento de costo y retraso, de ahí los intercambios observados. En el mediano, una hora de retraso ponderado vale lo que cuesta una hora del recurso más caro, de modo que el retraso converge en todas las semillas mientras el costo varía. Si la organización prefiere limitar el costo, debe expresarlo en la aptitud, por ejemplo con un presupuesto o con pesos configurables, y no esperar que el algoritmo lo infiera.

El sobrecosto sobre las actividades comunes en el grande sugiere que las preferencias aleatorias eligen recursos caros y que 50 generaciones no bastan para optimizar un término secundario en un cromosoma de 500 genes. Es una hipótesis que no se contrastó de forma aislada.

### Comparación crítica entre paradigmas

*Imperativo.* El decodificador y el ciclo evolutivo mantienen estado que cambia paso a paso: ocupación de recursos, fines de actividades, mejor individuo. Expresarlos de forma imperativa resulta directo y permitió optimizar los puntos críticos. Su riesgo es el estado que sobrevive entre llamadas: una caché del genético que no se vaciaba entre ejecuciones falseaba los tiempos medidos.

*Orientado a objetos.* Las invariantes en las entidades concentraron la validación en un lugar, válida tanto para el menú como para la carga de archivos. El polimorfismo de las reglas permite extender el motor sin modificarlo. El costo es de ceremonia y, en rutas muy frecuentes, de rendimiento: crear y validar objetos intervalo dentro del decodificador era una parte apreciable del tiempo.

*Funcional.* Las métricas como funciones puras son fáciles de probar y de reutilizar en la comparación, la interfaz y los procesos paralelos. La ausencia de efectos secundarios fue además la condición que hizo posible paralelizar sin sincronización. Para algoritmos con ocupación incremental, un estilo puramente funcional habría exigido copiar estructuras en cada paso.

*Declarativo.* Cada regla declara qué constituye una violación, separada del control que las aplica, en la línea de la separación entre lógica y control [14]. Esto hizo verificable cada restricción por separado y dio diagnósticos específicos. La implementación en Python no ofrece inferencia ni búsqueda con retroceso como un lenguaje lógico: el motor valida planes, pero no los genera.

*Paralelo.* El modelo de procesos independientes evita carreras de datos a cambio de copiar los datos y arrancar intérpretes. Exige que las funciones enviadas sean importables y los resultados serializables y deterministas, requisitos que condicionan el diseño del resto del sistema.

### Amenazas a la validez

Se usa un escenario por tamaño, por lo que los resultados no se generalizan a otras distribuciones de datos. Cinco semillas describen la variabilidad, pero no sustentan pruebas estadísticas. Los datos son sintéticos y no se conoce el óptimo de ninguna instancia. Los parámetros no se ajustaron sistemáticamente. Los tiempos dependen del equipo, de la versión de Python y de la alimentación eléctrica.

## Conclusiones

Se construyó un sistema que integra varios paradigmas en torno a un problema común, con un veredicto de factibilidad único y resultados reproducibles mediante semillas, huellas de escenario y pruebas de regresión.

Los dos algoritmos produjeron planes factibles en todas las ejecuciones. El genético no domina al algoritmo voraz: iguala a la mejor heurística en el escenario pequeño, reduce el retraso en el mediano y, en el grande, intercambia mayor cobertura por más costo y retraso. Estas diferencias se explican en buena medida por la jerarquía de la función de aptitud, que debe entenderse como una decisión de negocio y no como un detalle de implementación.

Evaluar contra más de una línea base evitó atribuir al algoritmo evolutivo mejoras que una regla de prioridad distinta consigue de inmediato. Como trabajo futuro se propone sembrar la población con varias heurísticas, hacer configurables los pesos de la aptitud, evaluar varios escenarios por tamaño y ajustar los parámetros de forma sistemática.

{{pendiente|Añadir aquí la conclusión sobre el rendimiento paralelo y reflejarla en el resumen.}}

## Referencias

[1] J. H. Holland, *Adaptation in Natural and Artificial Systems*. Ann Arbor, MI, USA: University of Michigan Press, 1975.

[2] D. E. Goldberg, *Genetic Algorithms in Search, Optimization, and Machine Learning*. Reading, MA, USA: Addison-Wesley, 1989.

[3] J. Blazewicz, J. K. Lenstra y A. H. G. Rinnooy Kan, "Scheduling subject to resource constraints: Classification and complexity," *Discrete Applied Mathematics*, vol. 5, no. 1, pp. 11–24, 1983.

[4] P. Brucker, A. Drexl, R. Möhring, K. Neumann y E. Pesch, "Resource-constrained project scheduling: Notation, classification, models, and methods," *European Journal of Operational Research*, vol. 112, no. 1, pp. 3–41, 1999.

[5] R. Kolisch y S. Hartmann, "Experimental investigation of heuristics for resource-constrained project scheduling: An update," *European Journal of Operational Research*, vol. 174, no. 1, pp. 23–37, 2006.

[6] S. Hartmann, "A competitive genetic algorithm for resource-constrained project scheduling," *Naval Research Logistics*, vol. 45, no. 7, pp. 733–750, 1998.

[7] L. Davis, "Applying adaptive algorithms to epistatic domains," en *Proc. 9th Int. Joint Conf. on Artificial Intelligence (IJCAI)*, 1985, pp. 162–163.

[8] G. M. Amdahl, "Validity of the single processor approach to achieving large scale computing capabilities," en *Proc. AFIPS Spring Joint Computer Conf.*, 1967, pp. 483–485.

[9] J. Hughes, "Why functional programming matters," *The Computer Journal*, vol. 32, no. 2, pp. 98–107, 1989.

[10] P. Van Roy, "Programming paradigms for dummies: What every programmer should know," en *New Computational Paradigms for Computer Music*, G. Assayag y A. Gerzso, Eds. París, Francia: IRCAM/Delatour, 2009.

[11] J. Backus, "Can programming be liberated from the von Neumann style? A functional style and its algebra of programs," *Communications of the ACM*, vol. 21, no. 8, pp. 613–641, 1978.

[12] B. Meyer, *Object-Oriented Software Construction*, 2.ª ed. Upper Saddle River, NJ, USA: Prentice Hall, 1997.

[13] Python Software Foundation, "multiprocessing — Process-based parallelism," documentación de Python. [En línea]. Disponible: https://docs.python.org/3/library/multiprocessing.html

[14] R. Kowalski, "Algorithm = logic + control," *Communications of the ACM*, vol. 22, no. 7, pp. 424–436, 1979.
