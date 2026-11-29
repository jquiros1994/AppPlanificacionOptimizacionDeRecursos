"""Menús «Recursos» (RF-01) y «Actividades» (RF-02)."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from planificador.dominio import (
    Actividad, EstadoActividad, EstadoRecurso, Intervalo, Prioridad, Recurso, TipoRecurso, ValidacionError,
)
from planificador.dominio import validaciones as v
from planificador.dominio.actividad import DURACION_MINIMA_HORAS
from planificador.interfaz import entrada as e
from planificador.interfaz.contexto import Contexto
from planificador.interfaz.formato import (
    detalle_actividad, detalle_recurso, fecha, tabla_actividades_escenario, tabla_recursos,
)
from planificador.interfaz.formularios import completar, crear_con_reintento


def _id_nuevo(existentes: Mapping[str, object], campo: str = "id") -> Callable[[str], str]:
    def convertir(texto: str) -> str:
        valor = v.texto(campo, texto)
        if valor in existentes:
            raise ValidacionError(campo, f"ID duplicado: {valor} ya existe")
        return valor
    return convertir


def _id_existente(existentes: Mapping[str, object], campo: str = "id") -> Callable[[str], str]:
    def convertir(texto: str) -> str:
        valor = v.texto(campo, texto)
        if valor not in existentes:
            raise ValidacionError(campo, f"{valor} no existe")
        return valor
    return convertir


def _mostrar_tabla(c: Contexto, resultado: tuple[str, str]) -> None:
    c.decir(resultado[0])
    if resultado[1]:
        c.decir(resultado[1])


# =============================== Recursos ==================================

def menu_recursos(c: Contexto) -> None:
    c.requerir_escenario()
    acciones = {
        "listar": listar_recursos, "nuevo": nuevo_recurso, "editar": editar_recurso,
        "desactivar": desactivar_recurso, "consultar": consultar_recurso,
    }
    while True:
        opcion = c.elegir("RECURSOS", [
            ("listar", "Listar"), ("nuevo", "Nuevo"), ("editar", "Editar"),
            ("desactivar", "Desactivar"), ("consultar", "Consultar"),
        ])
        if opcion is None:
            return
        c.proteger(lambda: acciones[opcion](c))


def listar_recursos(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    if not escenario.recursos:
        c.decir("No hay recursos registrados.")
        return
    _mostrar_tabla(c, tabla_recursos(escenario.recursos.values()))


def _campos_recurso(c: Contexto, existentes: Mapping[str, object]):
    return {
        "id": ("ID", _id_nuevo(existentes)),
        "nombre": ("Nombre", e.a_texto("nombre")),
        "tipo": ("Tipo (humano, equipo o unidad_operativa)", e.a_enum(TipoRecurso, "tipo")),
        "capacidad": ("Capacidad (actividades simultáneas)", e.a_entero_positivo("capacidad")),
        "costo_hora": ("Costo por hora", e.a_real("costo_hora")),
        "habilidades": ("Habilidades, separadas por comas", e.a_lista("habilidades", obligatoria=True)),
    }


def pedir_disponibilidad(c: Contexto) -> tuple[Intervalo, ...]:
    """Una o más ventanas. Cada una se valida al momento; Enter en el inicio termina."""
    ventanas: list[Intervalo] = []
    while True:
        numero = len(ventanas) + 1
        inicio = c.pedir(
            f"Ventana {numero}: inicio ({e.FORMATO_FECHA}" + (", Enter para terminar)" if ventanas else ")"),
            e.a_fecha("inicio"), opcional=bool(ventanas),
        )
        if inicio is None:
            return tuple(ventanas)
        fin = c.pedir(f"Ventana {numero}: fin ({e.FORMATO_FECHA})", e.a_fecha("fin"))
        try:
            ventanas.append(Intervalo(inicio, fin))
        except ValidacionError as error:
            c.error(f"{error}. Ingrese la ventana de nuevo.")


def nuevo_recurso(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    campos = _campos_recurso(c, escenario.recursos)
    valores = completar(c, campos)
    valores["disponibilidad"] = pedir_disponibilidad(c)
    recurso = crear_con_reintento(c, campos, valores, lambda d: Recurso(**d))
    escenario.agregar_recurso(recurso)
    c.sin_guardar = True
    c.decir(f"Recurso {recurso.id} guardado.")


def editar_recurso(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    recurso = escenario.obtener_recurso(c.pedir("ID del recurso a editar", _id_existente(escenario.recursos)))
    c.decir(detalle_recurso(recurso))
    c.decir("Enter conserva el valor actual.")
    campos = {
        "nombre": ("Nombre", e.a_texto("nombre"), recurso.nombre),
        "tipo": ("Tipo", e.a_enum(TipoRecurso, "tipo"), recurso.tipo.value),
        "capacidad": ("Capacidad", e.a_entero_positivo("capacidad"), recurso.capacidad),
        "costo_hora": ("Costo por hora", e.a_real("costo_hora"), recurso.costo_hora),
        "habilidades": ("Habilidades", e.a_lista("habilidades", obligatoria=True),
                        ",".join(sorted(recurso.habilidades))),
        "estado": ("Estado (activo o inactivo)", e.a_enum(EstadoRecurso, "estado"), recurso.estado.value),
    }
    cambios = _preguntar_cambios(c, campos)
    if c.confirmar("¿Reemplazar la disponibilidad?"):
        cambios["disponibilidad"] = pedir_disponibilidad(c)
    if not cambios:
        c.decir("No hay cambios.")
        return
    reintento = {k: valor[:2] for k, valor in campos.items()}
    crear_con_reintento(
        c, reintento, cambios, lambda d: escenario.editar_recurso(recurso.id, **d),
    )
    c.sin_guardar = True
    c.decir(f"Recurso {recurso.id} actualizado.")


def _preguntar_cambios(c: Contexto, campos: Mapping[str, tuple]) -> dict:
    """Pregunta cada campo mostrando el valor actual. Devuelve solo los que el usuario cambió."""
    cambios = {}
    for campo, (pregunta, convertir, actual) in campos.items():
        nuevo = c.pedir(pregunta, convertir, actual)
        if nuevo is not actual:
            cambios[campo] = nuevo
    return cambios


def desactivar_recurso(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    recurso = escenario.obtener_recurso(c.pedir("ID del recurso a desactivar", _id_existente(escenario.recursos)))
    if not recurso.esta_activo:
        c.decir(f"El recurso {recurso.id} ya está inactivo.")
        return
    if not c.confirmar(f"¿Desactivar {recurso.id} ({recurso.nombre})? "
                       "Las ejecuciones guardadas conservan su referencia"):
        c.decir("No se hicieron cambios.")
        return
    escenario.desactivar_recurso(recurso.id)
    c.sin_guardar = True
    c.decir(f"Recurso {recurso.id} desactivado. Las nuevas ejecuciones no podrán elegirlo.")


def consultar_recurso(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    c.decir(detalle_recurso(
        escenario.obtener_recurso(c.pedir("ID del recurso", _id_existente(escenario.recursos))),
    ))


# ============================== Actividades ================================

def menu_actividades(c: Contexto) -> None:
    c.requerir_escenario()
    acciones = {
        "listar": listar_actividades, "nueva": nueva_actividad, "editar": editar_actividad,
        "eliminar": eliminar_actividad, "detalle": ver_detalle,
    }
    while True:
        opcion = c.elegir("ACTIVIDADES", [
            ("listar", "Listar"), ("nueva", "Nueva"), ("editar", "Editar"),
            ("eliminar", "Eliminar pendiente"), ("detalle", "Ver detalle"),
        ])
        if opcion is None:
            return
        c.proteger(lambda: acciones[opcion](c))


def listar_actividades(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    if not escenario.actividades:
        c.decir("No hay actividades registradas.")
        return
    _mostrar_tabla(c, tabla_actividades_escenario(escenario.actividades.values()))


def _campos_actividad(existentes: Mapping[str, object] | None):
    campos = {
        "id": ("ID", _id_nuevo(existentes)) if existentes is not None else None,
        "descripcion": ("Descripción", e.a_texto("descripcion")),
        "duracion_horas": ("Duración en horas", e.a_real("duracion_horas", DURACION_MINIMA_HORAS)),
        "prioridad": ("Prioridad (baja, media, alta o critica)", e.a_enum(Prioridad, "prioridad")),
        "inicio_permitido": (f"Inicio permitido ({e.FORMATO_FECHA})", e.a_fecha("inicio_permitido")),
        "fecha_limite": (f"Fecha límite ({e.FORMATO_FECHA})", e.a_fecha("fecha_limite")),
        "habilidades_requeridas": ("Habilidades requeridas, separadas por comas (- ninguna)",
                                   e.a_lista("habilidades_requeridas")),
        "cantidad_recursos": ("Cantidad de recursos", e.a_entero_positivo("cantidad_recursos")),
        "dependencias": ("Dependencias, IDs separados por comas (- ninguna)", e.a_lista("dependencias")),
    }
    return {k: valor for k, valor in campos.items() if valor is not None}


def nueva_actividad(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    campos = _campos_actividad(escenario.actividades)
    valores = completar(c, campos)

    def crear(d: dict) -> Actividad:
        actividad = Actividad(**d)
        escenario.agregar_actividad(actividad)   # valida referencias y ciclos antes de guardar
        return actividad

    actividad = crear_con_reintento(c, campos, valores, crear, campo_de_referencias="dependencias")
    c.sin_guardar = True
    c.decir(f"Actividad {actividad.id} guardada.")


def editar_actividad(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    actividad = escenario.obtener_actividad(
        c.pedir("ID de la actividad a editar", _id_existente(escenario.actividades)))
    c.decir(detalle_actividad(actividad, escenario))
    c.decir("Enter conserva el valor actual.")
    base = _campos_actividad(None)
    actuales = {
        "descripcion": actividad.descripcion,
        "duracion_horas": actividad.duracion_horas,
        "prioridad": actividad.prioridad.name.lower(),
        "inicio_permitido": fecha(actividad.inicio_permitido),
        "fecha_limite": fecha(actividad.fecha_limite),
        "habilidades_requeridas": ",".join(sorted(actividad.habilidades_requeridas)) or "-",
        "cantidad_recursos": actividad.cantidad_recursos,
        "dependencias": ",".join(sorted(actividad.dependencias)) or "-",
    }
    campos = {k: (*base[k], actuales[k]) for k in actuales}
    cambios = _preguntar_cambios(c, campos)
    estado_actual = actividad.estado.value
    pregunta_estado = ("Estado (pendiente, asignada, completada o cancelada)", e.a_enum(EstadoActividad, "estado"))
    estado = c.pedir(*pregunta_estado, estado_actual)
    if estado is not estado_actual:
        cambios["estado"] = estado
    if not cambios:
        c.decir("No hay cambios.")
        return
    reintento = {k: valor[:2] for k, valor in campos.items()}
    reintento["estado"] = pregunta_estado
    # Si una dependencia nueva no existe o forma un ciclo, el escenario queda intacto y se vuelve a preguntar.
    crear_con_reintento(
        c, reintento, cambios, lambda d: escenario.editar_actividad(actividad.id, **d),
        campo_de_referencias="dependencias",
    )
    c.sin_guardar = True
    c.decir(f"Actividad {actividad.id} actualizada.")


def eliminar_actividad(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    actividad = escenario.obtener_actividad(
        c.pedir("ID de la actividad pendiente a eliminar", _id_existente(escenario.actividades)))
    if not c.confirmar(f"¿Eliminar {actividad.id} ({actividad.descripcion})?"):
        c.decir("No se hicieron cambios.")
        return
    escenario.eliminar_actividad(actividad.id)   # rechaza las no pendientes y las que otras necesitan
    c.sin_guardar = True
    c.decir(f"Actividad {actividad.id} eliminada.")


def ver_detalle(c: Contexto) -> None:
    escenario = c.requerir_escenario().escenario
    c.decir(detalle_actividad(
        escenario.obtener_actividad(c.pedir("ID de la actividad", _id_existente(escenario.actividades))),
        escenario,
    ))
