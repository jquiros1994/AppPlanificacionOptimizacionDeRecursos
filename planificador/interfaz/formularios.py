"""Formularios de varios campos con reintento por campo."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TypeVar

from planificador.dominio import CicloDependenciaError, ReferenciaError, ValidacionError
from planificador.interfaz.contexto import Contexto
from planificador.interfaz.entrada import Conversor

T = TypeVar("T")
# campo -> (texto de la pregunta, conversor)
Campos = Mapping[str, tuple[str, Conversor]]


def completar(c: Contexto, campos: Campos, valores: dict | None = None) -> dict:
    """Pregunta, en orden, los campos que aún no tienen valor. Cada respuesta se valida al instante."""
    valores = {} if valores is None else valores
    for campo, (pregunta, convertir) in campos.items():
        if campo not in valores:
            valores[campo] = c.pedir(pregunta, convertir)
    return valores


def crear_con_reintento(
    c: Contexto, campos: Campos, valores: dict, crear: Callable[[dict], T],
    campo_de_referencias: str | None = None,
) -> T:
    """Llama a `crear` con los valores. Si el dominio rechaza un campo, muestra el campo y el motivo
    y vuelve a preguntar solo ese campo. Nada se guarda hasta que `crear` termina sin error.

    campo_de_referencias es el campo que se corrige cuando falla una referencia o un ciclo
    de dependencias.
    """
    while True:
        try:
            return crear(valores)
        except ValidacionError as error:
            if error.campo not in campos:
                raise
            c.error(error)
            valores[error.campo] = c.pedir(*campos[error.campo])
        except (ReferenciaError, CicloDependenciaError) as error:
            if campo_de_referencias is None:
                raise
            c.error(error)
            valores[campo_de_referencias] = c.pedir(*campos[campo_de_referencias])
