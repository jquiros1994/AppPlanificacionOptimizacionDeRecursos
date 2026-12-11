"""Calidad: algoritmo inicial frente al genético sobre los mismos datos, con varias semillas."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, replace
from statistics import fmean, median, stdev
from typing import Any

from planificador.algoritmos import AlgoritmoBase, AlgoritmoGenetico, ConfiguracionGenetica
from planificador.algoritmos.comparacion import comparar, metricas_de_registro
from planificador.escenarios import ConfiguracionEscenario, generar_escenario
from planificador.funcional import tareas_retrasadas
from planificador.persistencia import (
    EscenarioGuardado, RegistroEjecucion, registro_de_base, registro_de_genetico,
)

REPETICIONES_GREEDY = 5
# Parámetros comunes a los tres tamaños (decisión D6 del plan): los valores por defecto.
COMUN = ConfiguracionGenetica(poblacion=30, generaciones=50, paciencia=15)


def escenario_de_experimento(tamano: str, semilla: int) -> EscenarioGuardado:
    return EscenarioGuardado.desde_generado(
        generar_escenario(ConfiguracionEscenario(tamano=tamano, semilla=semilla)))


def resumir(valores: Sequence[float]) -> tuple[float, float]:
    """Media y desviación estándar muestral (0 con un solo dato)."""
    return fmean(valores), stdev(valores) if len(valores) > 1 else 0.0


def _fila(registro: RegistroEjecucion, guardado: EscenarioGuardado) -> dict[str, Any]:
    """Métricas de una ejecución, comunes al algoritmo inicial y al genético."""
    metricas = metricas_de_registro(registro)
    actividades = guardado.escenario.actividades
    retrasos = tareas_retrasadas(registro.planificacion(), guardado.escenario)
    return {
        "factible": metricas.factible,
        "asignadas": metricas.asignadas,
        "pendientes": metricas.pendientes,
        "prioridad_pendiente": sum(int(actividades[i].prioridad) for i in registro.pendientes),
        "costo": metricas.costo,
        "horas_retraso": metricas.horas_retraso,
        "retraso_ponderado": sum(h * int(actividades[i].prioridad) for i, h in retrasos.items()),
        "actividades_retrasadas": len(retrasos),
        "recursos_usados": metricas.recursos_usados,
        "utilizacion_media": metricas.utilizacion_media,
        "conflictos_duros": len(registro.diagnostico["conflictos_duros"]),
        "aptitud": metricas.aptitud,
    }


def _conjunto_comun(inicial: RegistroEjecucion, genetico: RegistroEjecucion) -> dict[str, float]:
    """Costo y retraso sobre las actividades que ambos planes asignan.

    Separa el efecto de planificar mejor las mismas actividades del costo de asignar otras.
    """
    planes = [
        {f.actividad_id: f for f in r.tabla_actividades() if f.estado == "asignada"}
        for r in (inicial, genetico)
    ]
    comunes = sorted(planes[0].keys() & planes[1].keys())
    return {
        "comunes": len(comunes),
        "comun_costo_inicial": sum(planes[0][i].costo for i in comunes),
        "comun_costo_genetico": sum(planes[1][i].costo for i in comunes),
        "comun_retraso_inicial": sum(planes[0][i].retraso_horas for i in comunes),
        "comun_retraso_genetico": sum(planes[1][i].retraso_horas for i in comunes),
    }


def experimento_calidad(
    tamano: str, configuracion: ConfiguracionGenetica, semillas: Sequence[int],
    semilla_escenario: int = 2026, criterios: Iterable[str] = ("prioridad", "fecha_limite"),
    aviso: Callable[[str], None] = lambda _: None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Devuelve (una fila por ejecución, evolución de la aptitud por generación).

    El escenario es fijo (semilla_escenario); `semillas` varía solo el azar del genético.
    El algoritmo inicial es determinista: se repite únicamente para medir su tiempo.
    El genético se compara siempre con el inicial ordenado por prioridad.
    """
    guardado = escenario_de_experimento(tamano, semilla_escenario)
    comunes = {"tamano": tamano, "semilla_escenario": semilla_escenario, "huella": guardado.huella}
    filas: list[dict[str, Any]] = []
    evolucion: list[dict[str, Any]] = []

    for criterio in criterios:
        resultados = [AlgoritmoBase(guardado.escenario, guardado.horizonte, criterio).ejecutar()
                      for _ in range(REPETICIONES_GREEDY)]
        filas.append({
            **comunes, "algoritmo": "greedy", "criterio": criterio,
            **_fila(registro_de_base(resultados[0], guardado), guardado),
            "segundos": median(r.segundos for r in resultados),
        })
    inicial = registro_de_base(AlgoritmoBase(guardado.escenario, guardado.horizonte).ejecutar(), guardado)

    for semilla in semillas:
        actual = replace(configuracion, semilla=semilla)
        resultado = AlgoritmoGenetico(guardado.escenario, actual, guardado.horizonte).ejecutar()
        registro = registro_de_genetico(resultado, guardado)
        comparacion = comparar(metricas_de_registro(inicial), metricas_de_registro(registro))
        parametros = {"poblacion": actual.poblacion, "generaciones_maximas": actual.generaciones,
                      "semilla": semilla}
        filas.append({
            **comunes, "algoritmo": "genetico", "criterio": "prioridad", **parametros,
            "paciencia": actual.paciencia, **_fila(registro, guardado),
            "segundos": resultado.segundos,
            "generaciones": resultado.generaciones_ejecutadas,
            "motivo_parada": resultado.motivo_parada,
            "veredicto": comparacion.veredicto,
            **_conjunto_comun(inicial, registro),
        })
        evolucion.extend({"tamano": tamano, **parametros, **asdict(r)} for r in resultado.historial)
        aviso(f"{tamano} {actual.poblacion}x{actual.generaciones} semilla {semilla}: "
              f"{resultado.aptitud.asignadas} asignadas, {resultado.generaciones_ejecutadas} generaciones, "
              f"{resultado.segundos:.1f} s")
    return filas, evolucion
