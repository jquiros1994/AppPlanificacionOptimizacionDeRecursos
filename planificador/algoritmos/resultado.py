"""Detalle por actividad de una planificación (RF-04: tabla de resultados)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from planificador.dominio import EstadoActividad, Escenario, Planificacion


@dataclass(frozen=True)
class FilaActividad:
    """Una actividad pendiente de planificar: asignada (con horario y costo) o pendiente (con motivo)."""

    actividad_id: str
    estado: str                     # "asignada" o "pendiente"
    recursos: tuple[str, ...] = ()
    inicio: datetime | None = None
    fin: datetime | None = None
    costo: float = 0.0
    retraso_horas: float = 0.0
    motivo: str | None = None

    def a_dict(self) -> dict[str, object]:
        return {
            "actividad_id": self.actividad_id,
            "estado": self.estado,
            "recursos": list(self.recursos),
            "inicio": self.inicio.isoformat() if self.inicio else None,
            "fin": self.fin.isoformat() if self.fin else None,
            "costo": self.costo,
            "retraso_horas": self.retraso_horas,
            "motivo": self.motivo,
        }


def tabla_actividades(
    planificacion: Planificacion, escenario: Escenario, pendientes: Mapping[str, str],
) -> tuple[FilaActividad, ...]:
    """Una fila por asignación y una por cada actividad pendiente sin asignar, ordenadas por ID.

    Solo aparecen las actividades que el algoritmo debía planificar (estado PENDIENTE) y
    las que el plan asignó. Si una actividad tiene varias asignaciones (un plan inválido),
    cada una tiene su fila para que el problema sea visible.
    """
    filas = []
    for actividad_id in sorted(escenario.actividades):
        actividad = escenario.actividades[actividad_id]
        asignaciones = planificacion.asignaciones_de_actividad(actividad_id)
        for asignacion in asignaciones:
            retraso = max(0.0, (asignacion.intervalo.fin - actividad.fecha_limite).total_seconds() / 3600)
            filas.append(FilaActividad(
                actividad_id, "asignada", tuple(sorted(asignacion.recursos_ids)),
                asignacion.intervalo.inicio, asignacion.intervalo.fin,
                asignacion.calcular_costo(escenario.recursos), retraso,
            ))
        if not asignaciones and actividad.estado == EstadoActividad.PENDIENTE:
            filas.append(FilaActividad(
                actividad_id, "pendiente", motivo=pendientes.get(actividad_id, "sin motivo registrado"),
            ))
    return tuple(filas)


def tabla_como_texto(filas: tuple[FilaActividad, ...]) -> str:
    """Tabla alineada para la consola: actividad, recursos, inicio, fin, costo, retraso y estado."""
    encabezado = (f"{'Actividad':<10}{'Recursos':<16}{'Inicio':<17}{'Fin':<17}"
                  f"{'Costo':>12}{'Retraso h':>11}  Estado")
    lineas = [encabezado, "-" * len(encabezado)]
    for fila in filas:
        if fila.estado == "asignada":
            lineas.append(
                f"{fila.actividad_id:<10}{','.join(fila.recursos):<16}"
                f"{fila.inicio:%Y-%m-%d %H:%M}  {fila.fin:%Y-%m-%d %H:%M}  "
                f"{fila.costo:>10,.2f}{fila.retraso_horas:>11.2f}  asignada"
            )
        else:
            lineas.append(f"{fila.actividad_id:<10}{'-':<16}{'-':<17}{'-':<17}{'-':>12}{'-':>11}  "
                          f"pendiente: {fila.motivo}")
    return "\n".join(lineas)
