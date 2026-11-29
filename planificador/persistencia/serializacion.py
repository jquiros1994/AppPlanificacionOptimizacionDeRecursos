"""Conversión entre entidades del dominio y datos JSON.

La salida es determinista: conjuntos como listas ordenadas, fechas en ISO 8601,
enums por su valor (la prioridad por su nombre, que es más legible). Al leer, los
datos pasan por los mismos constructores y validadores que la interfaz, de modo
que un archivo no puede introducir datos que el sistema rechazaría al registrarlos.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any, TypeVar

from planificador.dominio import (
    Actividad, Asignacion, Escenario, Intervalo, Planificacion, PlanificadorError, Recurso,
)
from planificador.dominio.excepciones import ValidacionError

T = TypeVar("T")


class FormatoInvalido(ValueError):
    """Un dato no tiene el formato esperado. contexto indica dónde, por ejemplo 'recursos[2].capacidad'."""

    def __init__(self, contexto: str, motivo: str) -> None:
        self.contexto = contexto
        self.motivo = motivo
        super().__init__(f"{contexto}: {motivo}")


# --- Primitivas ------------------------------------------------------------

def fecha_a_texto(valor: datetime) -> str:
    return valor.isoformat()


def campo(datos: Mapping[str, Any], nombre: str, contexto: str) -> Any:
    if not isinstance(datos, Mapping):
        raise FormatoInvalido(contexto, "se esperaba un objeto")
    if nombre not in datos:
        raise FormatoInvalido(f"{contexto}.{nombre}" if contexto else nombre, "falta el campo")
    return datos[nombre]


def fecha_desde_texto(valor: Any, contexto: str) -> datetime:
    if not isinstance(valor, str):
        raise FormatoInvalido(contexto, "se esperaba una fecha en formato ISO 8601")
    try:
        return datetime.fromisoformat(valor)
    except ValueError:
        raise FormatoInvalido(contexto, f"fecha inválida {valor!r}") from None


def lista(valor: Any, contexto: str) -> list:
    if not isinstance(valor, list):
        raise FormatoInvalido(contexto, "se esperaba una lista")
    return valor


def construir(contexto: str, fabrica: Callable[[], T]) -> T:
    """Ejecuta el constructor del dominio y traduce sus errores con el contexto del archivo."""
    try:
        return fabrica()
    except ValidacionError as error:
        raise FormatoInvalido(f"{contexto}.{error.campo}", error.motivo) from error
    except PlanificadorError as error:
        raise FormatoInvalido(contexto, str(error)) from error


# --- Entidades ---------------------------------------------------------------

def intervalo_a_dict(intervalo: Intervalo) -> dict[str, str]:
    return {"inicio": fecha_a_texto(intervalo.inicio), "fin": fecha_a_texto(intervalo.fin)}


def intervalo_desde_dict(datos: Any, contexto: str) -> Intervalo:
    inicio = fecha_desde_texto(campo(datos, "inicio", contexto), f"{contexto}.inicio")
    fin = fecha_desde_texto(campo(datos, "fin", contexto), f"{contexto}.fin")
    return construir(contexto, lambda: Intervalo(inicio, fin))


def recurso_a_dict(recurso: Recurso) -> dict[str, Any]:
    return {
        "id": recurso.id,
        "nombre": recurso.nombre,
        "tipo": recurso.tipo.value,
        "capacidad": recurso.capacidad,
        "costo_hora": recurso.costo_hora,
        "habilidades": sorted(recurso.habilidades),
        "disponibilidad": [intervalo_a_dict(v) for v in recurso.disponibilidad],
        "estado": recurso.estado.value,
    }


def recurso_desde_dict(datos: Any, contexto: str) -> Recurso:
    ventanas = lista(campo(datos, "disponibilidad", contexto), f"{contexto}.disponibilidad")
    disponibilidad = tuple(
        intervalo_desde_dict(v, f"{contexto}.disponibilidad[{i}]") for i, v in enumerate(ventanas)
    )
    valores = {
        nombre: campo(datos, nombre, contexto)
        for nombre in ("id", "nombre", "tipo", "capacidad", "costo_hora", "habilidades", "estado")
    }
    return construir(contexto, lambda: Recurso(disponibilidad=disponibilidad, **valores))


def actividad_a_dict(actividad: Actividad) -> dict[str, Any]:
    return {
        "id": actividad.id,
        "descripcion": actividad.descripcion,
        "duracion_horas": actividad.duracion_horas,
        "prioridad": actividad.prioridad.name.lower(),
        "inicio_permitido": fecha_a_texto(actividad.inicio_permitido),
        "fecha_limite": fecha_a_texto(actividad.fecha_limite),
        "habilidades_requeridas": sorted(actividad.habilidades_requeridas),
        "cantidad_recursos": actividad.cantidad_recursos,
        "dependencias": sorted(actividad.dependencias),
        "estado": actividad.estado.value,
    }


def actividad_desde_dict(datos: Any, contexto: str) -> Actividad:
    fechas = {
        nombre: fecha_desde_texto(campo(datos, nombre, contexto), f"{contexto}.{nombre}")
        for nombre in ("inicio_permitido", "fecha_limite")
    }
    valores = {
        nombre: campo(datos, nombre, contexto)
        for nombre in ("id", "descripcion", "duracion_horas", "prioridad",
                       "habilidades_requeridas", "cantidad_recursos", "dependencias", "estado")
    }
    return construir(contexto, lambda: Actividad(**fechas, **valores))


# --- Escenario -----------------------------------------------------------------

def escenario_a_dict(escenario: Escenario, horizonte: Intervalo | None) -> dict[str, Any]:
    """Solo los datos que definen el problema; sirve también para calcular su huella."""
    return {
        "horizonte": intervalo_a_dict(horizonte) if horizonte else None,
        "recursos": [recurso_a_dict(r) for _, r in sorted(escenario.recursos.items())],
        "actividades": [actividad_a_dict(a) for _, a in sorted(escenario.actividades.items())],
    }


def escenario_desde_dict(datos: Any, contexto: str = "") -> tuple[Escenario, Intervalo | None]:
    prefijo = f"{contexto}." if contexto else ""
    recursos = [
        recurso_desde_dict(r, f"{prefijo}recursos[{i}]")
        for i, r in enumerate(lista(campo(datos, "recursos", contexto), f"{prefijo}recursos"))
    ]
    actividades = [
        actividad_desde_dict(a, f"{prefijo}actividades[{i}]")
        for i, a in enumerate(lista(campo(datos, "actividades", contexto), f"{prefijo}actividades"))
    ]
    horizonte_datos = campo(datos, "horizonte", contexto)
    horizonte = None if horizonte_datos is None else intervalo_desde_dict(horizonte_datos, f"{prefijo}horizonte")
    escenario = construir(contexto or "escenario", lambda: Escenario.desde_entidades(recursos, actividades))
    return escenario, horizonte


def huella_escenario(escenario: Escenario, horizonte: Intervalo | None) -> str:
    """SHA-256 de los datos canónicos. Dos ejecuciones son comparables si su huella coincide."""
    canonico = json.dumps(escenario_a_dict(escenario, horizonte), sort_keys=True,
                          separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


# --- Planificación -------------------------------------------------------------

def asignacion_a_dict(asignacion: Asignacion) -> dict[str, Any]:
    return {
        "actividad_id": asignacion.actividad_id,
        "recursos_ids": sorted(asignacion.recursos_ids),
        **intervalo_a_dict(asignacion.intervalo),
    }


def planificacion_desde_datos(asignaciones: Any, algoritmo: str, semilla: int | None,
                              contexto: str = "asignaciones") -> Planificacion:
    resultado = []
    for i, datos in enumerate(lista(asignaciones, contexto)):
        ubicacion = f"{contexto}[{i}]"
        recursos = lista(campo(datos, "recursos_ids", ubicacion), f"{ubicacion}.recursos_ids")
        resultado.append(Asignacion(
            str(campo(datos, "actividad_id", ubicacion)),
            frozenset(map(str, recursos)),
            intervalo_desde_dict(datos, ubicacion),
        ))
    return Planificacion(tuple(resultado), algoritmo, semilla)
