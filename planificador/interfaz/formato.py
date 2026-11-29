"""Presentación de datos en texto para la consola."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any

from planificador.dominio import Actividad, EstadoActividad, Escenario, Prioridad, Recurso, TipoRecurso
from planificador.persistencia import EscenarioGuardado, RegistroEjecucion
from planificador.reglas.resultado_validacion import ResultadoValidacion

LIMITE_FILAS = 25


def fecha(valor: datetime | None) -> str:
    return "-" if valor is None else f"{valor:%Y-%m-%d %H:%M}"


def tabla(encabezados: Sequence[str], filas: Iterable[Sequence[object]], derecha: Sequence[int] = ()) -> str:
    """Tabla alineada. `derecha` lista las columnas alineadas a la derecha (números)."""
    celdas = [[str(c) for c in fila] for fila in filas]
    anchos = [max([len(h)] + [len(f[i]) for f in celdas]) for i, h in enumerate(encabezados)]

    def linea(fila: Sequence[str]) -> str:
        return "  ".join(
            c.rjust(anchos[i]) if i in derecha else c.ljust(anchos[i]) for i, c in enumerate(fila)
        ).rstrip()

    return "\n".join([linea(encabezados), "-" * len(linea(encabezados)), *(linea(f) for f in celdas)])


def limitar(filas: list, limite: int = LIMITE_FILAS) -> tuple[list, str]:
    """Primeras filas y una nota con las que se omiten."""
    if len(filas) <= limite:
        return filas, ""
    return filas[:limite], f"... se muestran {limite} de {len(filas)}. Use «Consultar» con el ID para ver el detalle."


# --- Recursos y actividades -------------------------------------------------------

def _ventanas(recurso: Recurso) -> str:
    if not recurso.disponibilidad:
        return "sin ventanas"
    primera = recurso.disponibilidad[0]
    extra = f" (+{len(recurso.disponibilidad) - 1})" if len(recurso.disponibilidad) > 1 else ""
    return f"{primera.inicio:%m-%d %H:%M}/{primera.fin:%H:%M}{extra}"


def tabla_recursos(recursos: Iterable[Recurso]) -> tuple[str, str]:
    filas = [
        (r.id, r.nombre, r.tipo.value, ",".join(sorted(r.habilidades)), r.capacidad,
         f"{r.costo_hora:,.2f}", _ventanas(r), r.estado.value)
        for r in sorted(recursos, key=lambda r: r.id)
    ]
    mostradas, nota = limitar(filas)
    return tabla(("ID", "Nombre", "Tipo", "Habilidades", "Cap.", "Costo/h", "Disponibilidad", "Estado"),
                 mostradas, derecha=(4, 5)), nota


def detalle_recurso(recurso: Recurso) -> str:
    lineas = [
        f"Recurso {recurso.id}",
        f"  Nombre:        {recurso.nombre}",
        f"  Tipo:          {recurso.tipo.value}",
        f"  Capacidad:     {recurso.capacidad} actividades simultáneas",
        f"  Costo por hora: {recurso.costo_hora:,.2f}",
        f"  Habilidades:   {', '.join(sorted(recurso.habilidades))}",
        f"  Estado:        {recurso.estado.value}",
        f"  Disponibilidad ({len(recurso.disponibilidad)} ventanas):",
    ]
    lineas += [f"    {fecha(v.inicio)}  a  {fecha(v.fin)}" for v in recurso.disponibilidad]
    return "\n".join(lineas)


def tabla_actividades_escenario(actividades: Iterable[Actividad]) -> tuple[str, str]:
    filas = [
        (a.id, a.descripcion, f"{a.duracion_horas:g}", a.prioridad.name.lower(),
         f"{a.inicio_permitido:%m-%d %H:%M}/{a.fecha_limite:%m-%d %H:%M}",
         ",".join(sorted(a.habilidades_requeridas)) or "-", a.cantidad_recursos,
         ",".join(sorted(a.dependencias)) or "-", a.estado.value)
        for a in sorted(actividades, key=lambda a: a.id)
    ]
    mostradas, nota = limitar(filas)
    return tabla(("ID", "Descripción", "Horas", "Prioridad", "Ventana", "Habilidades", "Recursos",
                  "Depende de", "Estado"), mostradas, derecha=(2, 6)), nota


def detalle_actividad(actividad: Actividad, escenario: Escenario) -> str:
    dependientes = sorted(o.id for o in escenario.actividades.values() if actividad.id in o.dependencias)
    return "\n".join([
        f"Actividad {actividad.id}",
        f"  Descripción:      {actividad.descripcion}",
        f"  Duración:         {actividad.duracion_horas:g} h",
        f"  Prioridad:        {actividad.prioridad.name.lower()}",
        f"  Inicio permitido: {fecha(actividad.inicio_permitido)}",
        f"  Fecha límite:     {fecha(actividad.fecha_limite)}",
        f"  Habilidades:      {', '.join(sorted(actividad.habilidades_requeridas)) or '-'}",
        f"  Recursos:         {actividad.cantidad_recursos}",
        f"  Depende de:       {', '.join(sorted(actividad.dependencias)) or '-'}",
        f"  Dependen de ella: {', '.join(dependientes) or '-'}",
        f"  Estado:           {actividad.estado.value}",
    ])


def resumen_escenario(guardado: EscenarioGuardado) -> str:
    escenario = guardado.escenario
    resumen = guardado.resumen()
    por_prioridad = {p: sum(a.prioridad == p for a in escenario.actividades.values()) for p in Prioridad}
    por_estado = {e: sum(a.estado == e for a in escenario.actividades.values()) for e in EstadoActividad}
    por_tipo = {t: sum(r.tipo == t for r in escenario.recursos.values()) for t in TipoRecurso}
    con_dependencias = sum(bool(a.dependencias) for a in escenario.actividades.values())
    lineas = [
        f"Escenario: {resumen['nombre']}",
        f"  Origen:       {guardado.metadatos.get('origen', 'manual')}"
        + (f" (tamaño {resumen['tamano']}, semilla {resumen['semilla']})" if "tamano" in resumen else ""),
        f"  Horizonte:    {resumen['horizonte'] or 'no definido'}",
        f"  Recursos:     {resumen['recursos']} ({resumen['recursos_activos']} activos; "
        + ", ".join(f"{t.value} {n}" for t, n in por_tipo.items()) + ")",
        f"  Actividades:  {resumen['actividades']} ("
        + ", ".join(f"{p.name.lower()} {n}" for p, n in por_prioridad.items()) + ")",
        "  Estados:      " + ", ".join(f"{e.value} {n}" for e, n in por_estado.items() if n),
        f"  Dependencias: {resumen['dependencias']} en {con_dependencias} actividades",
    ]
    return "\n".join(lineas)


# --- Validación (RF-03) -------------------------------------------------------------

def informe_validacion(resultado: ResultadoValidacion) -> str:
    """Estado global, incidencias con regla, actividad, recurso, descripción y contexto; retrasos aparte."""
    lineas = [f"Estado: {'FACTIBLE' if resultado.factible else 'NO FACTIBLE'}", ""]
    duras = resultado.conflictos_duros
    lineas.append(f"Restricciones duras: {len(duras)} incidencia(s)")
    if duras:
        filas = []
        for i in duras:
            contexto = []
            if len(i.actividades_ids) > 1 or (i.actividades_ids and i.actividad_id is None):
                contexto.append("actividades " + ",".join(i.actividades_ids))
            if len(i.recursos_ids) > 1:
                contexto.append("recursos " + ",".join(i.recursos_ids))
            if i.inicio and i.fin:
                contexto.append(f"intervalo {fecha(i.inicio)} - {fecha(i.fin)}")
            filas.append((i.regla, i.actividad_id or "-", i.recurso_id or "-", i.mensaje, "; ".join(contexto)))
        lineas.append(tabla(("Regla", "Actividad", "Recurso", "Descripción", "Contexto"), filas))
    pendientes = resultado.actividades_pendientes
    lineas += ["", f"Actividades pendientes sin asignar: {', '.join(pendientes) if pendientes else 'ninguna'}"
               " (no invalidan el plan)"]
    lineas += ["", f"Retrasos respecto a la fecha límite (penalización, no violación): "
               f"{resultado.horas_retraso:,.2f} h en total"]
    retrasadas = {k: v for k, v in resultado.retrasos_por_actividad.items() if v > 0}
    if retrasadas:
        lineas.append(tabla(("Actividad", "Retraso h"), [(k, f"{v:,.2f}") for k, v in sorted(retrasadas.items())],
                            derecha=(1,)))
    return "\n".join(lineas)


# --- Ejecuciones (RF-10) ---------------------------------------------------------------

def tabla_historial(resumenes: list[dict[str, Any]]) -> str:
    filas = []
    for r in resumenes:
        if r.get("estado") == "DAÑADO":
            filas.append((r["id"], "-", "-", "-", "-", "DAÑADO: " + r.get("error", "")))
        else:
            filas.append((r["id"], r["fecha"], r["algoritmo"], r["semilla"] if r["semilla"] is not None else "-",
                          r["escenario"], r["estado"]))
    return tabla(("ID", "Fecha", "Algoritmo", "Semilla", "Escenario", "Estado"), filas)


def detalle_registro(registro: RegistroEjecucion) -> str:
    """Todo lo guardado, tal cual, sin recalcular."""
    m = registro.metricas
    lineas = [
        f"Ejecución {registro.id}  ({registro.fecha})",
        f"  Algoritmo:  {registro.algoritmo}",
        f"  Escenario:  {registro.escenario.get('nombre')}  (huella {registro.huella_escenario[:12]}...)",
        f"  Semillas:   algoritmo {registro.semillas.get('algoritmo')}, escenario {registro.semillas.get('escenario')}",
        "  Parámetros: " + ", ".join(f"{k}={v}" for k, v in registro.parametros.items()),
        f"  Estado:     {'FACTIBLE' if registro.factible else 'NO FACTIBLE'}",
        f"  Asignadas {m['asignadas']}, pendientes {m['pendientes']}, costo {m['costo']:,.2f}, "
        f"retraso {m['horas_retraso']:,.2f} h, aptitud {m['aptitud']:,.2f}",
        "  Tiempos:    " + ", ".join(f"{k.replace('_segundos', '')} {v:.3f} s" for k, v in registro.tiempos.items()),
    ]
    if registro.algoritmo == "genetico":
        lineas.append(f"  Generaciones: {m.get('generaciones_ejecutadas')} ({m.get('motivo_parada')})")
    return "\n".join(lineas)
