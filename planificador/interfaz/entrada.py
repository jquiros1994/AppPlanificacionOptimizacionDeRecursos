"""Conversores de texto a valores del dominio.

Cada conversor recibe lo que escribió el usuario y devuelve el valor validado o lanza
ValidacionError con el campo y el motivo, igual que el dominio. La consola los usa para
volver a preguntar solo el campo que falló.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from enum import Enum
from typing import TypeVar

from planificador.dominio import ValidacionError
from planificador.dominio import validaciones as v

E = TypeVar("E", bound=Enum)
Conversor = Callable[[str], object]

FORMATO_FECHA = "AAAA-MM-DD HH:MM"


def a_texto(campo: str) -> Conversor:
    return lambda texto: v.texto(campo, texto)


def a_entero(campo: str, minimo: int | None = None) -> Conversor:
    def convertir(texto: str) -> int:
        try:
            valor = int(texto)
        except ValueError:
            raise ValidacionError(campo, "debe ser un número entero") from None
        if minimo is not None and valor < minimo:
            raise ValidacionError(campo, f"debe ser mayor o igual a {minimo}")
        return valor
    return convertir


def a_entero_positivo(campo: str) -> Conversor:
    """Entero mayor o igual a 1, con el mensaje del dominio."""
    def convertir(texto: str) -> int:
        return v.entero_positivo(campo, a_entero(campo)(texto))
    return convertir


def a_real(campo: str, minimo: float = 0.0, *, estricto: bool = False) -> Conversor:
    def convertir(texto: str) -> float:
        try:
            valor = float(texto.replace(",", "."))
        except ValueError:
            raise ValidacionError(campo, "debe ser un número") from None
        return v.real_finito(campo, valor, minimo, estricto=estricto)
    return convertir


def a_probabilidad(campo: str) -> Conversor:
    def convertir(texto: str) -> float:
        valor = a_real(campo)(texto)
        if valor > 1:
            raise ValidacionError(campo, "debe estar entre 0 y 1")
        return valor
    return convertir


def a_paciencia(campo: str = "paciencia") -> Conversor:
    """Entero o la palabra «no» para desactivarla."""
    def convertir(texto: str) -> int | None:
        return None if texto.lower() in ("no", "ninguna") else a_entero(campo, 1)(texto)
    return convertir


def a_enum(tipo: type[E], campo: str) -> Callable[[str], E]:
    def convertir(texto: str) -> E:
        valor: object = int(texto) if texto.isdigit() else texto.lower()
        return v.enumerado(tipo, campo, valor)
    return convertir


def a_fecha(campo: str) -> Callable[[str], datetime]:
    def convertir(texto: str) -> datetime:
        try:
            valor = datetime.fromisoformat(texto.replace("T", " "))
        except ValueError:
            raise ValidacionError(campo, f"use el formato {FORMATO_FECHA}") from None
        return v.fecha_local(campo, valor)
    return convertir


def a_lista(campo: str, *, obligatoria: bool = False) -> Callable[[str], frozenset[str]]:
    """Textos separados por comas. «-» o vacío significa ninguno."""
    def convertir(texto: str) -> frozenset[str]:
        elementos = [] if texto in ("", "-") else [p.strip() for p in texto.split(",") if p.strip()]
        return v.conjunto_textos(campo, elementos, vacio=not obligatoria)
    return convertir


def a_si_no(texto: str) -> bool:
    respuesta = texto.strip().lower()
    if respuesta in ("s", "si", "sí", "y", "yes"):
        return True
    if respuesta in ("n", "no"):
        return False
    raise ValidacionError("respuesta", "escriba s o n")
