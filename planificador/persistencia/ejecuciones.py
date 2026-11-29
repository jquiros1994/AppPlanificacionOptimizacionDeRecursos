"""Historial de ejecuciones (RF-10).

Cada ejecución se guarda en su propio archivo E001.json, E002.json… con una copia
completa del escenario. Así, reabrirla muestra exactamente lo calculado aunque el
escenario original se haya editado o borrado, y no hace falta recalcular nada.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from planificador.algoritmos import ResultadoBase, ResultadoGenetico
from planificador.algoritmos.resultado import FilaActividad, tabla_actividades
from planificador.algoritmos.evaluador_aptitud import ResultadoAptitud
from planificador.dominio import PersistenciaError, Planificacion
from planificador.escenarios import EscenarioGenerado
from planificador.persistencia.archivos import VERSION_ESQUEMA, escribir_json_atomico, leer_json
from planificador.persistencia.escenarios import (
    EscenarioGuardado, como_guardado, escenario_a_documento, escenario_desde_documento,
)
from planificador.persistencia.serializacion import (
    FormatoInvalido, asignacion_a_dict, campo, planificacion_desde_datos,
)
from planificador.reglas.motor_reglas import MotorReglas

TIPO = "ejecucion"
CARPETA_PREDETERMINADA = Path("datos") / "ejecuciones"
_PATRON_ID = re.compile(r"E(\d{3,})")


@dataclass(frozen=True)
class RegistroEjecucion:
    """Todo lo que exige RF-10: identificador, fecha, escenario, algoritmo, parámetros,
    semillas, planificación, métricas y diagnóstico de reglas."""

    algoritmo: str
    fecha: str
    parametros: dict[str, Any]
    semillas: dict[str, int | None]
    escenario: dict[str, Any]
    asignaciones: list[dict[str, Any]]
    metricas: dict[str, Any]
    diagnostico: dict[str, Any]
    pendientes: dict[str, str] = field(default_factory=dict)
    evolucion: list[dict[str, Any]] = field(default_factory=list)
    tiempos: dict[str, float] = field(default_factory=dict)
    id: str | None = None

    @property
    def factible(self) -> bool:
        return bool(self.diagnostico.get("factible"))

    @property
    def huella_escenario(self) -> str:
        return self.escenario["huella"]

    def planificacion(self) -> Planificacion:
        return planificacion_desde_datos(self.asignaciones, self.algoritmo, self.semillas.get("algoritmo"))

    def tabla_actividades(self) -> tuple[FilaActividad, ...]:
        """Detalle por actividad (RF-04), calculado con la copia del escenario guardada."""
        return tabla_actividades(
            self.planificacion(), self.escenario_guardado().escenario, self.pendientes,
        )

    def escenario_guardado(self) -> EscenarioGuardado:
        return escenario_desde_documento(self.escenario, f"{self.id or 'ejecución'}.escenario")

    def resumen(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "fecha": self.fecha,
            "algoritmo": self.algoritmo,
            "semilla": self.semillas.get("algoritmo"),
            "escenario": self.escenario.get("nombre"),
            "estado": "FACTIBLE" if self.factible else "NO FACTIBLE",
            "costo": self.metricas.get("costo"),
            "asignadas": self.metricas.get("asignadas"),
            "pendientes": self.metricas.get("pendientes"),
        }

    def a_documento(self) -> dict[str, Any]:
        return {"tipo": TIPO, "version_esquema": VERSION_ESQUEMA, **asdict(self)}

    @classmethod
    def desde_documento(cls, datos: dict[str, Any], ruta: object = "") -> RegistroEjecucion:
        """Comprueba la estructura, el escenario embebido, su huella y las referencias del plan."""
        try:
            valores = {nombre: campo(datos, nombre, "") for nombre in (
                "id", "algoritmo", "fecha", "parametros", "semillas", "escenario",
                "asignaciones", "metricas", "diagnostico", "pendientes", "evolucion", "tiempos",
            )}
            for nombre, tipo in (("parametros", dict), ("semillas", dict), ("escenario", dict),
                                 ("asignaciones", list), ("metricas", dict), ("diagnostico", dict),
                                 ("pendientes", dict), ("evolucion", list), ("tiempos", dict),
                                 ("algoritmo", str), ("fecha", str)):
                if not isinstance(valores[nombre], tipo):
                    raise FormatoInvalido(nombre, f"se esperaba {tipo.__name__}")
            registro = cls(**valores)
            planificacion = registro.planificacion()
        except FormatoInvalido as error:
            raise PersistenciaError(ruta, f"{error.contexto}: {error.motivo}") from error

        guardado = registro.escenario_guardado()
        if guardado.huella != registro.escenario.get("huella"):
            raise PersistenciaError(ruta, "el escenario guardado no coincide con su huella: el archivo fue alterado")
        for asignacion in planificacion.asignaciones:
            faltantes = sorted(asignacion.recursos_ids - set(guardado.escenario.recursos))
            if asignacion.actividad_id not in guardado.escenario.actividades or faltantes:
                raise PersistenciaError(
                    ruta, f"la asignación de {asignacion.actividad_id} referencia datos que no existen "
                          f"en el escenario guardado {faltantes or ''}".rstrip(),
                )
        return registro


# --- Construcción de registros -------------------------------------------------

def crear_registro(
    algoritmo: str,
    planificacion: Planificacion,
    fuente: EscenarioGuardado | EscenarioGenerado,
    parametros: dict[str, Any],
    metricas: dict[str, Any],
    pendientes: dict[str, str],
    semilla_algoritmo: int | None = None,
    evolucion: list[dict[str, Any]] | None = None,
    tiempos: dict[str, float] | None = None,
) -> RegistroEjecucion:
    """El diagnóstico se calcula con el motor de reglas, el mismo que emite el veredicto en vivo."""
    guardado = como_guardado(fuente)
    documento = escenario_a_documento(guardado)
    validacion = MotorReglas(guardado.horizonte).validar(planificacion, guardado.escenario)
    return RegistroEjecucion(
        algoritmo=algoritmo,
        fecha=datetime.now().isoformat(timespec="seconds"),
        parametros=parametros,
        semillas={"algoritmo": semilla_algoritmo, "escenario": guardado.metadatos.get("semilla")},
        escenario=documento,
        asignaciones=[asignacion_a_dict(a) for a in planificacion.asignaciones],
        metricas=metricas,
        diagnostico=validacion.a_dict(),
        pendientes=dict(sorted(pendientes.items())),
        evolucion=list(evolucion or []),
        tiempos=dict(tiempos or {}),
    )


def _metricas(aptitud: ResultadoAptitud) -> dict[str, Any]:
    return {
        "aptitud": aptitud.valor,
        "costo": aptitud.costo,
        "horas_retraso": aptitud.horas_retraso,
        "asignadas": aptitud.asignadas,
        "pendientes": aptitud.pendientes,
        "factible": aptitud.factible,
    }


def registro_de_base(resultado: ResultadoBase,
                     fuente: EscenarioGuardado | EscenarioGenerado) -> RegistroEjecucion:
    return crear_registro(
        "greedy", resultado.planificacion, fuente,
        {"criterio_orden": resultado.criterio, "descripcion_criterio": resultado.descripcion_criterio},
        _metricas(resultado.aptitud), resultado.pendientes,
        tiempos={"algoritmo_segundos": resultado.segundos},
    )


def registro_de_genetico(resultado: ResultadoGenetico,
                         fuente: EscenarioGuardado | EscenarioGenerado) -> RegistroEjecucion:
    metricas = {
        **_metricas(resultado.aptitud),
        "generaciones_ejecutadas": resultado.generaciones_ejecutadas,
        "motivo_parada": resultado.motivo_parada,
        "base": _metricas(resultado.base.aptitud),
    }
    return crear_registro(
        "genetico", resultado.planificacion, fuente,
        {**asdict(resultado.configuracion), "criterio_orden": resultado.base.criterio},
        metricas, resultado.pendientes, resultado.configuracion.semilla,
        evolucion=[asdict(r) for r in resultado.historial],
        tiempos={"total_segundos": resultado.segundos, "base_segundos": resultado.base.segundos},
    )


# --- Repositorio ---------------------------------------------------------------

class RepositorioEjecuciones:
    """Guarda cada ejecución en <carpeta>/<ID>.json."""

    def __init__(self, carpeta: str | Path = CARPETA_PREDETERMINADA) -> None:
        self.carpeta = Path(carpeta)

    def siguiente_id(self) -> str:
        numeros = [
            int(coincidencia.group(1))
            for ruta in self.carpeta.glob("E*.json")
            if (coincidencia := _PATRON_ID.fullmatch(ruta.stem))
        ]
        return f"E{max(numeros, default=0) + 1:03d}"

    def guardar(self, registro: RegistroEjecucion) -> RegistroEjecucion:
        """Asigna el siguiente ID si no tiene uno. Nunca sobrescribe una ejecución existente."""
        if registro.id is None:
            registro = replace(registro, id=self.siguiente_id())
        ruta = self._ruta(registro.id)
        if ruta.exists():
            raise PersistenciaError(ruta, f"ya existe la ejecución {registro.id}")
        escribir_json_atomico(ruta, registro.a_documento())
        return registro

    def abrir(self, ejecucion_id: str) -> RegistroEjecucion:
        """Recupera la ejecución tal como se guardó, sin recalcular (RF-10)."""
        ruta = self._ruta(ejecucion_id)
        registro = RegistroEjecucion.desde_documento(leer_json(ruta, TIPO), ruta)
        if registro.id != ejecucion_id:
            raise PersistenciaError(ruta, f"el archivo contiene la ejecución {registro.id}, no {ejecucion_id}")
        return registro

    def listar(self) -> list[dict[str, Any]]:
        """Resumen por ejecución, ordenado por ID. Un archivo dañado aparece como tal y no interrumpe la lista."""
        resultado = []
        for ruta in sorted(self.carpeta.glob("E*.json"), key=lambda r: (len(r.stem), r.stem)):
            if not _PATRON_ID.fullmatch(ruta.stem):
                continue
            try:
                resultado.append(self.abrir(ruta.stem).resumen())
            except PersistenciaError as error:
                resultado.append({"id": ruta.stem, "estado": "DAÑADO", "error": error.motivo})
        return resultado

    def exportar(self, ejecucion_id: str, destino: str | Path) -> Path:
        """Copia validada de la ejecución en otra ubicación."""
        return escribir_json_atomico(destino, self.abrir(ejecucion_id).a_documento())

    def eliminar(self, ejecucion_id: str) -> None:
        """Borra la ejecución. La confirmación la pide la interfaz antes de llamar a este método."""
        ruta = self._ruta(ejecucion_id)
        if not ruta.exists():
            raise PersistenciaError(ruta, f"no existe la ejecución {ejecucion_id}")
        try:
            ruta.unlink()
        except OSError as error:
            raise PersistenciaError(ruta, f"no se pudo eliminar: {error}") from error

    def _ruta(self, ejecucion_id: str) -> Path:
        # Solo IDs con el formato E001: impide rutas como ../../archivo.
        if not isinstance(ejecucion_id, str) or not _PATRON_ID.fullmatch(ejecucion_id):
            raise PersistenciaError(ejecucion_id, "ID de ejecución inválido; use el formato E001")
        return self.carpeta / f"{ejecucion_id}.json"
