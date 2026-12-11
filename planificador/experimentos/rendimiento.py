"""Rendimiento: las mismas evaluaciones en secuencial y con distinta cantidad de procesos."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from time import process_time
from typing import Any

from planificador.dominio import Intervalo
from planificador.experimentos.calidad import escenario_de_experimento
from planificador.experimentos.vigilancia import Vigilante, con_corriente
from planificador.paralelo import (
    ConfiguracionParalela, ResultadoModalidad, ejecutar_paralelo, ejecutar_secuencial,
    preparar_trabajos,
)
from planificador.paralelo.evaluaciones import Evaluador

# El secuencial usa un solo proceso: su tiempo de pared debe ser casi su tiempo de CPU.
# Si es mucho mayor, el equipo estuvo ocupado o suspendido y la medición no vale.
TOLERANCIA_CPU = 1.25


def experimento_paralelo(
    tamano: str, nombre_evaluador: str, crear_evaluador: Callable[[Intervalo], Evaluador],
    evaluaciones: int, procesos: Sequence[int], repeticiones: int,
    semilla: int = 2026, semilla_escenario: int = 2026, intentos: int = 3,
    aviso: Callable[[str], None] = lambda _: None,
) -> list[dict[str, Any]]:
    """Una fila por medición. Todas usan el mismo escenario, trabajos y semillas.

    crear_evaluador recibe el horizonte del escenario. Cada repetición mide primero el modo
    secuencial y después cada cantidad de procesos; `equivalente` compara sus resultados con
    los del secuencial de la misma repetición.

    Una medición es `valida` si no hubo suspensiones, el equipo tuvo corriente al empezar y
    al terminar y, en el secuencial, el tiempo de pared es coherente con el de CPU. Si alguna
    medición de una repetición no es válida, la repetición se vuelve a hacer hasta `intentos`
    veces. Las filas descartadas se conservan, con `valida` falso, para que se vean.
    """
    guardado = escenario_de_experimento(tamano, semilla_escenario)
    evaluador = crear_evaluador(guardado.horizonte)
    trabajos = preparar_trabajos(ConfiguracionParalela(evaluaciones, max(procesos), semilla))
    filas: list[dict[str, Any]] = []

    with Vigilante() as vigilante:
        def medir(repeticion: int, intento: int, cantidad: int,
                  ejecutar: Callable[[], ResultadoModalidad], base: ResultadoModalidad | None,
                  base_valida: bool = True):
            interrupciones, energia_inicio, cpu = vigilante.interrupciones, con_corriente(), process_time()
            medida = ejecutar()
            cpu = process_time() - cpu
            base = base or medida
            sin_interrupcion = vigilante.interrupciones == interrupciones
            con_energia = energia_inicio is not False and con_corriente() is not False
            cpu_coherente = cantidad > 1 or medida.segundos <= TOLERANCIA_CPU * cpu + 0.05
            equivalente = medida.resultados == base.resultados
            valida = sin_interrupcion and con_energia and cpu_coherente
            correcta = equivalente and not medida.fallos and not base.fallos and medida.segundos > 0
            filas.append({
                "tamano": tamano, "evaluador": nombre_evaluador, "evaluaciones": evaluaciones,
                "repeticion": repeticion, "intento": intento, "modalidad": medida.modalidad,
                "procesos": cantidad, "segundos": medida.segundos,
                "cpu_segundos": cpu if cantidad == 1 else None,
                "fallos": medida.fallos, "equivalente": equivalente, "valida": valida,
                "motivo_descarte": None if valida else (
                    "suspensión" if not sin_interrupcion else "batería" if not con_energia else "tiempo de CPU"),
                "aceleracion": base.segundos / medida.segundos if valida and base_valida and correcta else None,
            })
            aviso(f"{tamano} {nombre_evaluador} rep {repeticion}.{intento} {medida.modalidad} "
                  f"x{cantidad}: {medida.segundos:.2f} s{'' if valida else '  (descartada)'}")
            return medida, valida

        for repeticion in range(1, repeticiones + 1):
            for intento in range(1, intentos + 1):
                inicio = len(filas)
                secuencial, secuencial_valida = medir(repeticion, intento, 1,
                                      lambda: ejecutar_secuencial(guardado.escenario, trabajos, evaluador), None)
                for cantidad in procesos:
                    medir(repeticion, intento, cantidad,
                          lambda c=cantidad: ejecutar_paralelo(guardado.escenario, trabajos, evaluador, c),
                          secuencial, secuencial_valida)
                if all(f["valida"] for f in filas[inicio:]):
                    break
    return filas
