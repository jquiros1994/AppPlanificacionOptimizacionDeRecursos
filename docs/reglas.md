# Motor de reglas y restricciones

Implementa RF-03 en `planificador/reglas`. El motor solo inspecciona: no cambia
asignaciones ni entidades.

## Uso

```python
from planificador.reglas.motor_reglas import MotorReglas

resultado = MotorReglas(horizonte).validar(planificacion, escenario)
resultado.factible                  # True si no hay conflictos duros
resultado.conflictos_duros          # incidencias con regla, IDs, mensaje e intervalo
resultado.actividades_pendientes    # sin asignar; no invalidan
resultado.retrasos_por_actividad    # penalización; no invalida
resultado.a_dict()                  # serializable en JSON
```

Desde el menú: **Validar planificación** y elegir una ejecución guardada.

## Veredicto

Una planificación es **FACTIBLE** cuando no tiene ningún conflicto duro. Las actividades
pendientes sin asignar y los retrasos se informan en apartados separados.

## Restricciones duras

| Regla | Clase | Códigos | Se incumple cuando |
|---|---|---|---|
| Integridad de referencias | `ReglaReferencias` | `REFERENCIA_ACTIVIDAD`, `REFERENCIA_RECURSO` | La asignación nombra una actividad o un recurso que no existe |
| Habilidades compatibles | `ReglaHabilidades` | `HABILIDADES` | Un recurso asignado no tiene todas las habilidades requeridas |
| Estado activo | `ReglaEstadoRecurso` | `RECURSO_INACTIVO` | Se asigna un recurso inactivo |
| Disponibilidad completa | `ReglaDisponibilidad` | `DISPONIBILIDAD` | Ninguna ventana del recurso cubre todo el intervalo |
| Capacidad y conflictos de horario | `ReglaCapacidad` | `CAPACIDAD` | Un recurso supera su capacidad; informa las actividades y el tramo exacto |
| Cantidad de recursos | `ReglaCantidadRecursos` | `CANTIDAD_RECURSOS` | El número asignado difiere del requerido |
| Dependencias terminadas | `ReglaDependencias` | `DEPENDENCIAS`, `DEPENDENCIA_SIN_ASIGNACION`, `DEPENDENCIA_CANCELADA` | La actividad empieza antes de que termine su dependencia, o esta no se puede dar por terminada |
| Inicio permitido | `ReglaInicioPermitido` | `INICIO_PERMITIDO` | La actividad empieza antes de lo permitido |
| Integridad de la asignación | `ReglaIntegridad` | `ASIGNACION_DUPLICADA`, `DURACION_INCORRECTA`, `ESTADO_NO_PLANIFICABLE` | Hay dos asignaciones, la duración no coincide o la actividad está completada o cancelada |

`ReglaIntegridad` también emite `ACTIVIDAD_SIN_ASIGNACION`, de categoría **pendiente**,
que no invalida el plan.

**Regla opcional:** `ReglaHorizonte` (`FUERA_DE_HORIZONTE`) se agrega cuando el motor
recibe un horizonte. No es una de las restricciones del enunciado; muestra cómo extender
el motor sin modificarlo.

## Convenciones

- Los intervalos son semiabiertos: una tarea que termina a las 10:00 no choca con otra
  que empieza a las 10:00.
- **Estados de una dependencia:** `COMPLETADA` se cumple; `CANCELADA` es conflicto si la
  sucesora está en el plan; en cualquier otro caso la dependencia debe estar en el mismo
  plan y terminar antes o en el instante en que empieza la sucesora.
- Dos ventanas de disponibilidad contiguas no se unen: un intervalo debe caber completo
  en una de ellas. El generador no produce ventanas contiguas.

## Retraso

`calcular_retrasos` obtiene, por actividad asignada, las horas entre la fecha límite y su
fin (cero si termina a tiempo). Es una penalización de optimización: el algoritmo genético
la pondera por prioridad (ver [genetico.md](genetico.md)).

## Diagnóstico

Cada `Incidencia` tiene `regla`, `mensaje`, `actividad_id`, `recurso_id`,
`actividades_ids`, `recursos_ids`, `inicio`, `fin` y `categoria`. Los identificadores se
guardan ordenados. `resultado.por_regla()` cuenta las incidencias por código.

Ejemplo del enunciado: R001 con capacidad 1 en A001 (08:00–12:00) y A004 (10:00–13:00)
produce una incidencia `CAPACIDAD` con ambos IDs y el intervalo 10:00–12:00.

## Agregar una regla

```python
from planificador.reglas.incidencia import Incidencia
from planificador.reglas.regla_base import Regla

class ReglaSinFinesDeSemana(Regla):
    def evaluar(self, planificacion, escenario):
        return [
            Incidencia("FIN_DE_SEMANA", "La actividad cae en fin de semana", a.actividad_id)
            for a in planificacion.asignaciones if a.intervalo.inicio.weekday() >= 5
        ]

motor = MotorReglas()
motor.agregar_regla(ReglaSinFinesDeSemana())
```

## Pruebas

`tests/test_motor_reglas.py` y `tests/test_validacion.py` cubren los casos positivos y
negativos y los ejemplos del enunciado.
