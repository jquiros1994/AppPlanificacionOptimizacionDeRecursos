"""Comparación (RF-09), análisis funcional (RF-06) y procesamiento paralelo (RF-07)."""

from __future__ import annotations

from functools import partial

from planificador.algoritmos import ConfiguracionGenetica, evaluar_genetico
from planificador.algoritmos.comparacion import comparar, como_texto, horizonte_del_escenario, metricas_de_registro
from planificador.funcional import (
    agrupar_actividades_por_prioridad, comparar_operaciones, costos_por_recurso, filtrar_recursos_activos,
    tareas_retrasadas, utilizacion_por_recurso,
)
from planificador.interfaz import entrada as e
from planificador.interfaz.contexto import Cancelado, Contexto, ErrorDeUso
from planificador.interfaz.formato import tabla
from planificador.interfaz.menu_ejecucion import aviso_de_tamano, elegir_ejecucion
from planificador.paralelo import (
    ConfiguracionParalela, comparar_ejecuciones, ejecutar_paralelo, ejecutar_secuencial, preparar_trabajos,
)
from planificador.paralelo.evaluaciones import ResultadoModalidad
from planificador.paralelo.simulacion import evaluar_muestra


# =============================== RF-09 ===================================

def comparar_resultados(c: Contexto) -> None:
    """Compara dos ejecuciones guardadas. Si no usaron los mismos datos, la comparación no es válida."""
    primera = elegir_ejecucion(c, "ID de la primera ejecución (la de referencia)")
    segunda = elegir_ejecucion(c, "ID de la segunda ejecución")
    comparacion = comparar(
        metricas_de_registro(primera, f"{primera.id} {primera.algoritmo}"),
        metricas_de_registro(segunda, f"{segunda.id} {segunda.algoritmo}"),
    )
    c.decir(como_texto(comparacion))


# =============================== RF-06 ===================================

def analisis_funcional(c: Contexto) -> None:
    fuente = c.elegir("ANÁLISIS FUNCIONAL: ¿sobre qué datos?", [
        ("escenario", "El escenario activo (recursos activos, actividades por prioridad)"),
        ("ejecucion", "Una ejecución guardada (todas las métricas)"),
    ])
    if fuente is None:
        return
    if fuente == "escenario":
        escenario, plan, horizonte = c.requerir_escenario().escenario, None, None
    else:
        registro = elegir_ejecucion(c, "ID de la ejecución")
        guardado = registro.escenario_guardado()
        escenario, plan = guardado.escenario, registro.planificacion()
        horizonte = guardado.horizonte or horizonte_del_escenario(escenario)

    opciones = [("activos", "Recursos activos"), ("prioridad", "Actividades por prioridad")]
    if plan is not None:
        opciones += [
            ("costos", "Costo por recurso"), ("retrasadas", "Tareas retrasadas"),
            ("utilizacion", "Utilización por recurso"),
            ("equivalencias", "Comparación funcional frente a imperativa (3 operaciones)"),
        ]
    acciones = {
        "activos": lambda: _recursos_activos(c, escenario),
        "prioridad": lambda: _por_prioridad(c, escenario),
        "costos": lambda: _costos(c, plan, escenario),
        "retrasadas": lambda: _retrasadas(c, plan, escenario),
        "utilizacion": lambda: _utilizacion(c, plan, escenario, horizonte),
        "equivalencias": lambda: _equivalencias(c, plan, escenario),
    }
    while True:
        opcion = c.elegir("Métrica", opciones)
        if opcion is None:
            return
        c.proteger(acciones[opcion])


def _recursos_activos(c: Contexto, escenario) -> None:
    activos = filtrar_recursos_activos(escenario.recursos.values())
    c.decir(f"Recursos activos: {len(activos)} de {len(escenario.recursos)}")
    c.decir(tabla(("ID", "Nombre", "Tipo"), [(r.id, r.nombre, r.tipo.value) for r in sorted(activos, key=lambda r: r.id)]))


def _por_prioridad(c: Contexto, escenario) -> None:
    grupos = agrupar_actividades_por_prioridad(escenario.actividades.values())
    c.decir(tabla(("Prioridad", "Actividades", "IDs"),
                  [(p.name.lower(), len(a), ",".join(sorted(x.id for x in a)[:8]) + ("..." if len(a) > 8 else ""))
                   for p, a in sorted(grupos.items(), reverse=True)], derecha=(1,)))


def _costos(c: Contexto, plan, escenario) -> None:
    costos = costos_por_recurso(plan, escenario)
    c.decir(tabla(("Recurso", "Costo"), [(r, f"{v:,.2f}") for r, v in costos.items() if v or r in {
        rid for a in plan.asignaciones for rid in a.recursos_ids}], derecha=(1,)))
    c.decir(f"Costo total: {sum(costos.values()):,.2f}")


def _retrasadas(c: Contexto, plan, escenario) -> None:
    retrasos = tareas_retrasadas(plan, escenario)
    if not retrasos:
        c.decir("Ninguna tarea termina después de su fecha límite.")
        return
    c.decir(tabla(("Actividad", "Retraso h"), [(a, f"{h:,.2f}") for a, h in retrasos.items()], derecha=(1,)))
    c.decir(f"{len(retrasos)} tareas retrasadas, {sum(retrasos.values()):,.2f} h en total "
            "(penalización de optimización, no una violación).")


def _utilizacion(c: Contexto, plan, escenario, horizonte) -> None:
    utilizacion = utilizacion_por_recurso(plan, escenario, horizonte)
    c.decir(tabla(("Recurso", "Utilización"),
                  [(r, "n/d (sin disponibilidad)" if u is None else f"{u * 100:.1f} %") for r, u in utilizacion.items()],
                  derecha=(1,)))
    c.decir("Utilización = horas asignadas / (horas disponibles × capacidad), dentro del horizonte.")


def _equivalencias(c: Contexto, plan, escenario) -> None:
    nombres = {
        "recursos_activos": "Filtrar recursos activos",
        "costo_total": "Calcular el costo total",
        "actividades_por_prioridad": "Agrupar actividades por prioridad",
    }
    resultado = comparar_operaciones(plan, escenario)
    c.decir(tabla(("Operación", "Versión funcional = imperativa"),
                  [(nombres[k], "sí" if ok else "NO") for k, ok in resultado.items()]))
    c.decir("La versión funcional usa filter, map/fsum y reduce sin modificar las entradas; la imperativa acumula "
            "en variables locales. Ninguna cambia la planificación ni el escenario.")


# =============================== RF-07 ===================================

def _describir(modalidad: ResultadoModalidad) -> str:
    return (f"{modalidad.modalidad}: {modalidad.segundos:.3f} s, {len(modalidad.resultados)} evaluaciones, "
            f"{modalidad.fallos} fallos")


def procesamiento_paralelo(c: Contexto) -> None:
    guardado = c.requerir_escenario()
    evaluador_nombre = c.elegir("Qué evaluar en cada trabajo", [
        ("muestra", "Muestra aleatoria evaluada con el motor de reglas (rápido)"),
        ("genetico", "Algoritmo genético completo (intensivo en CPU)"),
    ], salir="Cancelar")
    if evaluador_nombre is None:
        raise Cancelado
    evaluaciones = c.pedir("Número de evaluaciones independientes", e.a_entero_positivo("evaluaciones"), 4)
    procesos = c.pedir("Cantidad de procesos", e.a_entero_positivo("procesos"), 2)
    semilla = c.pedir("Semilla", e.a_entero("semilla"), 2026)
    configuracion = ConfiguracionParalela(evaluaciones, procesos, semilla)
    if evaluador_nombre == "genetico":
        poblacion = c.pedir("Población de cada evaluación", e.a_entero("poblacion", 2), 20)
        generaciones = c.pedir("Generaciones de cada evaluación", e.a_entero("generaciones", 1), 20)
        # partial sí se puede enviar a otros procesos; una lambda no.
        evaluador = partial(evaluar_genetico, horizonte=guardado.horizonte,
                            configuracion=ConfiguracionGenetica(poblacion=poblacion, generaciones=generaciones))
        aviso_de_tamano(c)
    else:
        evaluador = evaluar_muestra

    accion = c.elegir("PROCESAMIENTO PARALELO", [
        ("secuencial", "Ejecutar secuencial"), ("paralelo", "Ejecutar paralelo"),
        ("comparar", "Comparar secuencial y paralelo"),
    ], salir="Cancelar")
    if accion is None:
        raise Cancelado
    trabajos = preparar_trabajos(configuracion)
    escenario = guardado.escenario
    c.avisar_operacion_larga(f"{evaluaciones} evaluaciones independientes ({accion})")
    if accion == "secuencial":
        c.decir(_describir(ejecutar_secuencial(escenario, trabajos, evaluador)))
    elif accion == "paralelo":
        c.decir(_describir(ejecutar_paralelo(escenario, trabajos, evaluador, procesos)))
    else:
        comparacion = comparar_ejecuciones(escenario, configuracion, evaluador)
        c.decir(_describir(comparacion.secuencial))
        c.decir(_describir(comparacion.paralelo))
        aceleracion = comparacion.aceleracion
        c.decir(f"Evaluaciones: {evaluaciones}   Procesos: {procesos}   Semilla: {semilla}")
        c.decir(f"Resultados equivalentes: {'sí' if comparacion.equivalentes else 'NO'}")
        c.decir("Aceleración: " + ("no válida (hubo fallos o resultados diferentes)" if aceleracion is None
                                   else f"{aceleracion:.2f}×" + (" (desaceleración)" if aceleracion < 1 else "")))
        c.decir(comparacion.resumen()["observacion"])
        if aceleracion is not None and aceleracion < 1:
            c.decir("Crear procesos y copiar los datos cuesta tiempo: con pocas evaluaciones o cargas pequeñas "
                    "el paralelismo no compensa.")
