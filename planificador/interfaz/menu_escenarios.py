"""Menú «Escenarios» (RF-08): generar, cargar, guardar y ver el resumen."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from planificador.dominio import Escenario, ValidacionError
from planificador.escenarios import ConfiguracionEscenario, generar_escenario
from planificador.interfaz import entrada as e
from planificador.interfaz.contexto import Cancelado, Contexto
from planificador.interfaz.formato import resumen_escenario
from planificador.persistencia import EscenarioGuardado, cargar_escenario, guardar_escenario, listar_escenarios

TAMANOS = (
    ("pequeno", "Pequeño: 20 actividades y 5 recursos"),
    ("mediano", "Mediano: 100 actividades y 20 recursos"),
    ("grande", "Grande: 500 actividades y 50 recursos"),
)


def menu_escenarios(c: Contexto) -> None:
    acciones = {
        "generar": generar, "vacio": crear_vacio, "cargar": cargar,
        "guardar": guardar, "resumen": ver_resumen,
    }
    while True:
        opcion = c.elegir("ESCENARIOS", [
            ("generar", "Generar (pequeño, mediano o grande, con semilla)"),
            ("vacio", "Crear un escenario vacío para registrar datos a mano"),
            ("cargar", "Cargar desde un archivo"),
            ("guardar", "Guardar el escenario activo"),
            ("resumen", "Ver resumen"),
        ])
        if opcion is None:
            return
        c.proteger(lambda: acciones[opcion](c))


def generar(c: Contexto) -> None:
    if not c.puede_reemplazar_escenario():
        raise Cancelado
    tamano = c.elegir("Tamaño del escenario", TAMANOS, salir="Cancelar")
    if tamano is None:
        raise Cancelado
    semilla = c.pedir("Semilla", e.a_entero("semilla"), 2026)
    c.decir(f"Generando el escenario {tamano} con la semilla {semilla}...")
    generado = generar_escenario(ConfiguracionEscenario(tamano=tamano, semilla=semilla))
    c.activar(EscenarioGuardado.desde_generado(generado))
    c.decir(f"Escenario generado: {c.escenario.nombre}. Los mismos valores producen siempre los mismos datos.")
    c.decir(resumen_escenario(c.escenario))


def crear_vacio(c: Contexto) -> None:
    if not c.puede_reemplazar_escenario():
        raise Cancelado
    nombre = c.pedir("Nombre del escenario", e.a_texto("nombre"))
    c.activar(EscenarioGuardado(Escenario(), None, nombre, {"origen": "manual"}))
    c.sin_guardar = True
    c.decir(f"Escenario «{nombre}» creado, sin recursos ni actividades. "
            "Agréguelos desde los menús Recursos y Actividades.")


def cargar(c: Contexto) -> None:
    if not c.puede_reemplazar_escenario():
        raise Cancelado
    disponibles: list[Path] = [c.ejemplo] if c.ejemplo.exists() else []
    danados = []
    for fila in listar_escenarios(c.carpeta_escenarios):
        if fila["estado"] == "ok":
            disponibles.append(c.carpeta_escenarios / fila["archivo"])
        else:
            danados.append(fila)
    if disponibles:
        c.decir("Escenarios disponibles:")
        for numero, ruta in enumerate(disponibles, 1):
            c.decir(f"  {numero}. {ruta}")
    for fila in danados:
        c.decir(f"  (no se puede cargar) {fila['archivo']}: {fila['error']}")
    respuesta = c.preguntar("Número de la lista o ruta del archivo")
    if respuesta.isdigit() and 1 <= int(respuesta) <= len(disponibles):
        ruta = disponibles[int(respuesta) - 1]
    else:
        ruta = Path(respuesta)
    # Si el archivo es inválido, cargar_escenario lanza el error y el escenario activo no cambia.
    c.activar(cargar_escenario(ruta))
    c.decir(f"Escenario cargado desde {ruta}.")
    c.decir(resumen_escenario(c.escenario))


_NOMBRE_ARCHIVO = re.compile(r"[\w.\- ]+")


def guardar(c: Contexto) -> None:
    activo = c.requerir_escenario()

    def nombre_valido(texto: str) -> str:
        nombre = e.a_texto("nombre")(texto)
        if not _NOMBRE_ARCHIVO.fullmatch(nombre) or nombre.startswith("."):
            raise ValidacionError("nombre", "use solo letras, números, espacios, guiones y puntos")
        return nombre

    nombre = c.pedir("Nombre del archivo (sin .json)", nombre_valido, activo.nombre)
    ruta = c.carpeta_escenarios / f"{nombre}.json"
    if ruta.exists() and not c.confirmar(f"{ruta} ya existe. ¿Sobrescribirlo?"):
        raise Cancelado
    guardar_escenario(ruta, replace(activo, nombre=nombre))
    c.escenario = replace(activo, nombre=nombre)
    c.sin_guardar = False
    c.decir(f"Escenario guardado en {ruta}.")


def ver_resumen(c: Contexto) -> None:
    c.decir(resumen_escenario(c.requerir_escenario()))
