"""Algoritmo inicial greedy (RF-04)."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

from planificador.algoritmos.decodificador import Decodificador
from planificador.algoritmos.evaluador_aptitud import EvaluadorAptitud, ResultadoAptitud
from planificador.dominio.enums import EstadoActividad
from planificador.dominio.escenario import Escenario
from planificador.dominio.excepciones import ValidacionError
from planificador.dominio.intervalo import Intervalo
from planificador.dominio.planificacion import Planificacion
from planificador.funcional import filtrar_recursos_activos, ordenar_actividades


CRITERIOS_ORDEN = {
    "prioridad": "prioridad descendente, fecha límite e ID",
    "fecha_limite": "fecha límite, prioridad descendente e ID",
}


@dataclass(frozen=True)
class ResultadoBase:
    planificacion: Planificacion
    pendientes: dict[str, str]
    aptitud: ResultadoAptitud
    segundos: float
    criterio: str = "prioridad"

    @property
    def descripcion_criterio(self) -> str:
        return CRITERIOS_ORDEN[self.criterio]


class AlgoritmoBase:
    """Asigna las actividades por prioridad descendente, fecha límite e ID, usando los recursos más baratos."""

    nombre = "greedy"

    def __init__(
        self, escenario: Escenario, horizonte: Intervalo | None = None, criterio: str = "prioridad",
    ) -> None:
        if criterio not in CRITERIOS_ORDEN:
            raise ValidacionError("criterio", f"use uno de: {', '.join(CRITERIOS_ORDEN)}")
        if not filtrar_recursos_activos(escenario.recursos.values()):
            raise ValidacionError("escenario", "no hay recursos activos")
        if not any(a.estado == EstadoActividad.PENDIENTE for a in escenario.actividades.values()):
            raise ValidacionError("escenario", "no hay actividades pendientes")
        self._escenario = escenario
        self._criterio = criterio
        self._decodificador = Decodificador(escenario, horizonte)
        self._evaluador = EvaluadorAptitud(escenario, horizonte)

    @staticmethod
    def orden(escenario: Escenario, criterio: str = "prioridad") -> tuple[str, ...]:
        """Orden determinista: los empates siempre se resuelven por ID."""
        pendientes = [a for a in escenario.actividades.values() if a.estado == EstadoActividad.PENDIENTE]
        if criterio == "fecha_limite":
            return tuple(a.id for a in sorted(pendientes, key=lambda a: (a.fecha_limite, -a.prioridad, a.id)))
        if criterio != "prioridad":
            raise ValidacionError("criterio", f"use uno de: {', '.join(CRITERIOS_ORDEN)}")
        return tuple(a.id for a in ordenar_actividades(pendientes))

    def ejecutar(self) -> ResultadoBase:
        inicio = perf_counter()
        self._evaluador.limpiar_cache()
        genes = [(actividad_id, 0) for actividad_id in self.orden(self._escenario, self._criterio)]
        decodificado = self._decodificador.decodificar(genes)
        planificacion = Planificacion(decodificado.asignaciones, self.nombre)
        aptitud = self._evaluador.evaluar(planificacion)
        return ResultadoBase(
            planificacion, decodificado.pendientes, aptitud, perf_counter() - inicio, self._criterio,
        )
