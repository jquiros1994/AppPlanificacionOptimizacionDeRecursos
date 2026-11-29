"""Menú «Historial y persistencia» (RF-10)."""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path

from planificador.algoritmos import AlgoritmoBase, AlgoritmoGenetico, ConfiguracionGenetica
from planificador.algoritmos.comparacion import comparar, como_texto, metricas_de_registro
from planificador.interfaz import entrada as e
from planificador.interfaz.contexto import Cancelado, Contexto, ErrorDeUso
from planificador.interfaz.formato import detalle_registro, tabla_historial
from planificador.interfaz.menu_ejecucion import (
    elegir_ejecucion, id_en, mostrar_tabla, mostrar_totales,
)
from planificador.persistencia import RegistroEjecucion, registro_de_base, registro_de_genetico


def menu_historial(c: Contexto) -> None:
    acciones = {"listar": listar, "abrir": abrir, "exportar": exportar, "eliminar": eliminar}
    while True:
        opcion = c.elegir("HISTORIAL Y PERSISTENCIA", [
            ("listar", "Listar ejecuciones guardadas"),
            ("abrir", "Abrir (muestra lo guardado, sin recalcular)"),
            ("exportar", "Exportar a un archivo"),
            ("eliminar", "Eliminar (con confirmación)"),
        ])
        if opcion is None:
            return
        c.proteger(lambda: acciones[opcion](c))


def listar(c: Contexto) -> None:
    listado = c.historial.listar()
    c.decir(tabla_historial(listado) if listado else "No hay ejecuciones guardadas.")
    c.decir(f"Carpeta: {c.historial.carpeta}")


def abrir(c: Contexto) -> None:
    registro = elegir_ejecucion(c, "ID de la ejecución a abrir")
    c.decir(detalle_registro(registro))
    c.decir()
    mostrar_tabla(c, registro)
    mostrar_totales(c, registro)
    if registro.algoritmo == "genetico" and registro.evolucion:
        c.decir(f"Evolución registrada: {len(registro.evolucion)} generaciones, aptitud "
                f"de {registro.evolucion[0]['mejor']:,.0f} a {registro.evolucion[-1]['mejor']:,.0f}.")
    if c.confirmar("¿Ejecutar de nuevo con los mismos datos y parámetros para comprobar la reproducibilidad?"):
        reejecutar(c, registro)


def reejecutar(c: Contexto, original: RegistroEjecucion) -> RegistroEjecucion:
    """Repite la ejecución con la copia del escenario y los mismos parámetros y semilla."""
    guardado = original.escenario_guardado()
    c.avisar_operacion_larga(f"nueva ejecución de {original.id} ({original.algoritmo})")
    if original.algoritmo == "greedy":
        resultado = AlgoritmoBase(
            guardado.escenario, guardado.horizonte, original.parametros.get("criterio_orden", "prioridad"),
        ).ejecutar()
        nuevo = registro_de_base(resultado, guardado)
    else:
        validos = {f.name for f in fields(ConfiguracionGenetica)}
        configuracion = ConfiguracionGenetica(**{k: v for k, v in original.parametros.items() if k in validos})
        resultado = AlgoritmoGenetico(
            guardado.escenario, configuracion, guardado.horizonte,
            original.parametros.get("criterio_orden", "prioridad"),
        ).ejecutar()
        nuevo = registro_de_genetico(resultado, guardado)
    nuevo = c.historial.guardar(nuevo)

    igual = nuevo.asignaciones == original.asignaciones and nuevo.metricas["costo"] == original.metricas["costo"]
    c.decir(f"Nueva ejecución guardada con el ID {nuevo.id}.")
    c.decir(como_texto(comparar(metricas_de_registro(original, f"{original.id} original"),
                                metricas_de_registro(nuevo, f"{nuevo.id} repetida"))))
    c.decir("Reproducible: las asignaciones y el costo coinciden con la ejecución original." if igual else
            "No reproducible: el resultado difiere de la ejecución original.")
    return nuevo


def exportar(c: Contexto) -> None:
    registro = elegir_ejecucion(c, "ID de la ejecución a exportar")
    destino = c.pedir("Archivo de destino", e.a_texto("destino"), f"{registro.id}_exportada.json")
    ruta = c.historial.exportar(registro.id, Path(destino))
    c.decir(f"Ejecución {registro.id} exportada a {ruta}.")


def eliminar(c: Contexto) -> None:
    listado = c.historial.listar()
    if not listado:
        raise ErrorDeUso("No hay ejecuciones guardadas")
    c.decir(tabla_historial(listado))
    identificador = c.pedir("ID de la ejecución a eliminar", id_en({r["id"]: r for r in listado}))
    if not c.confirmar(f"¿Eliminar {identificador}? Esta acción no se puede deshacer"):
        c.decir("No se eliminó nada.")
        return
    c.historial.eliminar(identificador)
    c.decir(f"Ejecución {identificador} eliminada.")
