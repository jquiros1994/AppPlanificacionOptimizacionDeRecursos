"""Ejecutar el algoritmo inicial (RF-04) y el genético (RF-05), y validar una planificación (RF-03)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import fields

from planificador.algoritmos import AlgoritmoBase, AlgoritmoGenetico, ConfiguracionGenetica, ResultadoGenetico
from planificador.algoritmos.algoritmo_base import CRITERIOS_ORDEN
from planificador.algoritmos.comparacion import comparar, como_texto, metricas_de_registro
from planificador.algoritmos.resultado import tabla_como_texto
from planificador.dominio import ValidacionError
from planificador.interfaz import entrada as e
from planificador.interfaz.contexto import Cancelado, Contexto, ErrorDeUso
from planificador.interfaz.formato import informe_validacion, tabla, tabla_historial
from planificador.interfaz.formularios import crear_con_reintento
from planificador.persistencia import RegistroEjecucion, registro_de_base, registro_de_genetico
from planificador.reglas.motor_reglas import MotorReglas

FILAS_TABLA = 40
ACTIVIDADES_ESCENARIO_GRANDE = 300


# --- Utilidades compartidas con otros menús --------------------------------------------

def id_en(existentes: Mapping[str, object], campo: str = "id"):
    def convertir(texto: str) -> str:
        valor = e.a_texto(campo)(texto)
        if valor not in existentes:
            raise ValidacionError(campo, f"{valor} no existe")
        return valor
    return convertir


def elegir_ejecucion(c: Contexto, pregunta: str) -> RegistroEjecucion:
    """Muestra el historial y devuelve la ejecución elegida, tal como se guardó."""
    listado = c.historial.listar()
    if not listado:
        raise ErrorDeUso("No hay ejecuciones guardadas. Ejecute primero un algoritmo")
    c.decir(tabla_historial(listado))
    identificador = c.pedir(pregunta, id_en({r["id"]: r for r in listado}))
    return c.historial.abrir(identificador)


def mostrar_totales(c: Contexto, registro: RegistroEjecucion) -> None:
    m = registro.metricas
    tiempo = registro.tiempos.get("total_segundos", registro.tiempos.get("algoritmo_segundos", 0.0))
    c.decir(f"Asignadas: {m['asignadas']}   Pendientes: {m['pendientes']}   "
            f"Costo acumulado: {m['costo']:,.2f}   Retraso: {m['horas_retraso']:,.2f} h")
    c.decir(f"Factibilidad: {'FACTIBLE' if registro.factible else 'NO FACTIBLE'}   "
            f"Tiempo de cómputo: {tiempo:.3f} s")


def mostrar_tabla(c: Contexto, registro: RegistroEjecucion, completa: bool = False) -> None:
    """Tabla por actividad con el motivo de cada pendiente. Limitada si es muy larga."""
    filas = registro.tabla_actividades()
    mostradas = filas if completa else filas[:FILAS_TABLA]
    c.decir(tabla_como_texto(mostradas))
    if len(mostradas) < len(filas):
        c.decir(f"... se muestran {len(mostradas)} de {len(filas)} actividades. "
                f"El detalle completo está en Historial > Abrir {registro.id}.")
    for conflicto in registro.diagnostico["conflictos_duros"]:
        c.decir(f"  Conflicto {conflicto['regla']}: {conflicto['mensaje']}")


def aviso_de_tamano(c: Contexto) -> None:
    if len(c.requerir_escenario().escenario.actividades) >= ACTIVIDADES_ESCENARIO_GRANDE:
        c.decir("Aviso: es un escenario grande; la optimización puede tardar varios minutos.")


def evolucion_como_texto(resultado: ResultadoGenetico, maximo: int = 20) -> str:
    historial = resultado.historial
    paso = max(1, math.ceil(len(historial) / maximo))
    elegidas = [r for i, r in enumerate(historial) if i % paso == 0 or i == len(historial) - 1]
    return tabla(
        ("Generación", "Mejor", "Promedio", "Peor", "Factibles"),
        [(r.generacion, f"{r.mejor:,.2f}", f"{r.promedio:,.2f}", f"{r.peor:,.2f}", r.factibles) for r in elegidas],
        derecha=(0, 1, 2, 3, 4),
    )


# --- RF-04 ------------------------------------------------------------------------------

def ejecutar_inicial(c: Contexto) -> None:
    guardado = c.requerir_escenario()
    criterio = c.elegir("Criterio de ordenamiento (los empates se resuelven por ID)",
                        list(CRITERIOS_ORDEN.items()), salir="Cancelar")
    if criterio is None:
        raise Cancelado
    algoritmo = AlgoritmoBase(guardado.escenario, guardado.horizonte, criterio)   # rechaza datos sin recursos o actividades
    c.avisar_operacion_larga("algoritmo inicial")
    resultado = algoritmo.ejecutar()
    registro = c.historial.guardar(registro_de_base(resultado, guardado))

    c.decir(f"Algoritmo inicial terminado (criterio: {resultado.descripcion_criterio}).")
    mostrar_tabla(c, registro)
    mostrar_totales(c, registro)
    c.decir(f"Ejecución guardada con el ID {registro.id}. Para consultarla: Historial > Abrir {registro.id}.")


# --- RF-05 ------------------------------------------------------------------------------

def _campos_geneticos() -> dict:
    return {
        "poblacion": ("Población", e.a_entero("poblacion")),
        "generaciones": ("Generaciones máximas", e.a_entero("generaciones")),
        "prob_mutacion": ("Probabilidad de mutación (0 a 1, por gen)", e.a_probabilidad("prob_mutacion")),
        "prob_cruce": ("Probabilidad de cruzamiento (0 a 1)", e.a_probabilidad("prob_cruce")),
        "elitismo": ("Elitismo (individuos que pasan sin cambios)", e.a_entero("elitismo")),
        "semilla": ("Semilla", e.a_entero("semilla")),
        "paciencia": ("Paciencia (generaciones sin mejora, o «no»)", e.a_paciencia()),
        "tamano_torneo": ("Tamaño del torneo", e.a_entero("tamano_torneo")),
    }


def pedir_configuracion_genetica(c: Contexto) -> ConfiguracionGenetica:
    """Cada valor se valida al ingresarlo; los rangos cruzados (por ejemplo elitismo menor que la
    población) se validan antes de iniciar y se vuelve a preguntar solo el campo erróneo."""
    campos = _campos_geneticos()
    predeterminados = {f.name: f.default for f in fields(ConfiguracionGenetica)}
    c.decir("Parámetros del algoritmo genético. Enter conserva el valor indicado.")
    valores = {campo: c.pedir(pregunta, convertir, predeterminados[campo])
               for campo, (pregunta, convertir) in campos.items()}
    return crear_con_reintento(c, campos, valores, lambda d: ConfiguracionGenetica(**d))


def _inicial_guardado(c: Contexto, guardado, criterio: str) -> RegistroEjecucion | None:
    """Algoritmo inicial ya guardado para estos mismos datos y criterio. Es determinista: repetirlo no aporta nada."""
    for fila in c.historial.listar():
        if fila.get("algoritmo") != "greedy" or fila.get("estado") == "DAÑADO":
            continue
        registro = c.historial.abrir(fila["id"])
        if registro.huella_escenario == guardado.huella and registro.parametros.get("criterio_orden") == criterio:
            return registro
    return None


def ejecutar_genetico(c: Contexto) -> None:
    guardado = c.requerir_escenario()
    configuracion = pedir_configuracion_genetica(c)
    algoritmo = AlgoritmoGenetico(guardado.escenario, configuracion, guardado.horizonte)  # rechaza datos sin recursos o actividades

    c.avisar_operacion_larga(
        f"algoritmo genético (población {configuracion.poblacion}, "
        f"hasta {configuracion.generaciones} generaciones, semilla {configuracion.semilla})")
    aviso_de_tamano(c)

    def progreso(registro, total: int) -> None:
        if registro.generacion % max(1, total // 10) == 0 or registro.generacion == total:
            c.decir(f"  generación {registro.generacion}/{total}: mejor aptitud {registro.mejor:,.0f}")

    resultado = algoritmo.ejecutar(progreso)
    inicial = _inicial_guardado(c, guardado, resultado.base.criterio)
    reutilizado = inicial is not None
    if inicial is None:
        inicial = c.historial.guardar(registro_de_base(resultado.base, guardado))
    genetico = c.historial.guardar(registro_de_genetico(resultado, guardado))

    c.decir(f"Optimización terminada: {resultado.generaciones_ejecutadas} generaciones "
            f"({resultado.motivo_parada}). Semilla {configuracion.semilla}.")
    c.decir(f"Tiempo: inicial {resultado.base.segundos:.3f} s, evolución {resultado.segundos_evolucion:.3f} s, "
            f"total {resultado.segundos:.3f} s.")
    c.decir()
    mostrar_totales(c, genetico)
    c.decir()
    c.decir(como_texto(comparar(
        metricas_de_registro(inicial, f"{inicial.id} inicial"),
        metricas_de_registro(genetico, f"{genetico.id} genético"))))
    c.decir()
    c.decir("Evolución de la aptitud (menor es mejor):")
    c.decir(evolucion_como_texto(resultado))
    c.decir()
    if reutilizado:
        c.decir(f"Ejecución guardada: {genetico.id} (genético). Se comparó con {inicial.id}, el algoritmo "
                "inicial ya guardado para los mismos datos.")
    else:
        c.decir(f"Ejecuciones guardadas: {inicial.id} (algoritmo inicial) y {genetico.id} (genético).")
    if c.confirmar("¿Ver el detalle por actividad del genético?"):
        mostrar_tabla(c, genetico)


# --- RF-03 ------------------------------------------------------------------------------

def validar_planificacion(c: Contexto) -> None:
    """Valida una planificación guardada contra la copia de su escenario. No modifica nada."""
    registro = elegir_ejecucion(c, "ID de la planificación a validar")
    guardado = registro.escenario_guardado()
    c.decir(f"Validando {registro.id} ({registro.algoritmo}) contra su escenario guardado...")
    resultado = MotorReglas(guardado.horizonte).validar(registro.planificacion(), guardado.escenario)
    c.decir(informe_validacion(resultado))
    c.decir("Validación terminada. No se modificó ninguna asignación.")
