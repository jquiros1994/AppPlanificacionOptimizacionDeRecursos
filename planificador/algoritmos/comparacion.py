"""Comparación de dos ejecuciones sobre el mismo escenario (RF-09)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import isclose
from statistics import fmean
from typing import TYPE_CHECKING

from planificador.dominio import Intervalo
from planificador.funcional import utilizacion_por_recurso

if TYPE_CHECKING:
    # Solo para anotar tipos: persistencia importa algoritmos, así que no se importa en tiempo de ejecución.
    from planificador.persistencia.ejecuciones import RegistroEjecucion

MEJORO, EMPEORO, SIN_CAMBIO, INFORMATIVA = "mejoró", "empeoró", "sin cambio", "informativa"
VEREDICTOS = ("mejoró", "empeoró", "intercambio", "sin cambios", "no válida")


@dataclass(frozen=True)
class MetricasEjecucion:
    """Las métricas que RF-09 compara, calculadas desde una ejecución guardada o recién hecha."""

    etiqueta: str
    algoritmo: str
    huella_escenario: str
    horizonte: tuple[datetime, datetime] | None
    factible: bool
    asignadas: int
    pendientes: int
    costo: float
    horas_retraso: float
    recursos_usados: int
    utilizacion_media: float | None
    violaciones: dict[str, int]
    segundos: float | None
    aptitud: float

    @property
    def violaciones_total(self) -> int:
        return sum(self.violaciones.values())


def metricas_de_registro(registro: RegistroEjecucion, etiqueta: str | None = None) -> MetricasEjecucion:
    """Calcula las métricas con la copia del escenario guardada en la ejecución.

    El tiempo es el de cómputo del algoritmo. En el genético incluye el cálculo de la
    solución inicial (greedy); el tiempo de la evolución sola está en `registro.tiempos`.
    La utilización media es el promedio de la utilización de los recursos que tienen
    disponibilidad dentro del horizonte (horas asignadas / horas disponibles × capacidad).
    """
    guardado = registro.escenario_guardado()
    planificacion = registro.planificacion()
    horizonte = guardado.horizonte or horizonte_del_escenario(guardado.escenario)
    utilizaciones = [
        valor for valor in utilizacion_por_recurso(planificacion, guardado.escenario, horizonte).values()
        if valor is not None
    ]
    tiempos = registro.tiempos
    return MetricasEjecucion(
        etiqueta=etiqueta or registro.id or registro.algoritmo,
        algoritmo=registro.algoritmo,
        huella_escenario=registro.huella_escenario,
        horizonte=(guardado.horizonte.inicio, guardado.horizonte.fin) if guardado.horizonte else None,
        factible=registro.factible,
        asignadas=int(registro.metricas["asignadas"]),
        pendientes=int(registro.metricas["pendientes"]),
        costo=float(registro.metricas["costo"]),
        horas_retraso=float(registro.metricas["horas_retraso"]),
        recursos_usados=len({rid for a in planificacion.asignaciones for rid in a.recursos_ids}),
        utilizacion_media=fmean(utilizaciones) if utilizaciones else None,
        violaciones={k: int(v) for k, v in registro.diagnostico.get("violaciones_por_regla", {}).items()},
        segundos=tiempos.get("total_segundos", tiempos.get("algoritmo_segundos")),
        aptitud=float(registro.metricas["aptitud"]),
    )


def horizonte_del_escenario(escenario) -> Intervalo:
    """Sin horizonte guardado, se usa el rango de las disponibilidades de los recursos."""
    ventanas = [v for r in escenario.recursos.values() for v in r.disponibilidad]
    return Intervalo(min(v.inicio for v in ventanas), max(v.fin for v in ventanas))


@dataclass(frozen=True)
class FilaComparacion:
    """Una métrica en las dos ejecuciones. diferencia = segunda - primera."""

    clave: str
    nombre: str
    primera: float | bool | None
    segunda: float | bool | None
    diferencia: float | None
    porcentaje: float | None        # None si la base es cero o no aplica
    juicio: str

    def a_dict(self) -> dict[str, object]:
        return {
            "metrica": self.clave, "primera": self.primera, "segunda": self.segunda,
            "diferencia": self.diferencia, "porcentaje": self.porcentaje, "juicio": self.juicio,
        }


@dataclass(frozen=True)
class ComparacionResultados:
    primera: MetricasEjecucion
    segunda: MetricasEjecucion
    valida: bool
    advertencias: tuple[str, ...]
    filas: tuple[FilaComparacion, ...]
    veredicto: str
    interpretacion: str

    def fila(self, clave: str) -> FilaComparacion:
        return next(f for f in self.filas if f.clave == clave)

    def a_dict(self) -> dict[str, object]:
        return {
            "primera": self.primera.etiqueta, "segunda": self.segunda.etiqueta,
            "valida": self.valida, "advertencias": list(self.advertencias),
            "veredicto": self.veredicto, "interpretacion": self.interpretacion,
            "filas": [f.a_dict() for f in self.filas],
        }


# clave, nombre, sentido: +1 más es mejor, -1 menos es mejor, 0 solo informativa
_METRICAS = (
    ("asignadas", "Actividades asignadas", +1),
    ("pendientes", "Actividades pendientes", -1),
    ("costo", "Costo acumulado", -1),
    ("horas_retraso", "Horas de retraso", -1),
    ("recursos_usados", "Recursos utilizados", 0),
    ("utilizacion_media", "Utilización media", 0),
    ("violaciones_total", "Violaciones de reglas", -1),
    ("segundos", "Tiempo de cómputo (s)", 0),
    ("aptitud", "Aptitud (menor es mejor)", -1),
)
# El veredicto se basa en lo que el usuario recibe: cobertura, costo, retraso y validez.
# La aptitud pondera esas mismas métricas y los pendientes son el complemento de asignadas.
_DECISIVAS = ("asignadas", "costo", "horas_retraso", "violaciones_total")


def comparar(primera: MetricasEjecucion, segunda: MetricasEjecucion) -> ComparacionResultados:
    """Compara `segunda` frente a `primera` (por ejemplo, genético frente a algoritmo inicial).

    Las diferencias son segunda - primera. El porcentaje se omite cuando la base es cero.
    Si las ejecuciones no usaron los mismos datos, la comparación no es válida.
    """
    advertencias = []
    if primera.huella_escenario != segunda.huella_escenario:
        advertencias.append("Los escenarios no son equivalentes (los datos son distintos): "
                            "la comparación no es válida.")
    elif primera.horizonte != segunda.horizonte:
        advertencias.append("Los horizontes de planificación son distintos: la comparación no es válida.")
    valida = not advertencias

    filas = [_fila_factible(primera, segunda, valida)]
    for clave, nombre, sentido in _METRICAS:
        filas.append(_fila(clave, nombre, sentido, getattr(primera, clave), getattr(segunda, clave), valida))
    filas.extend(_filas_violaciones(primera, segunda, valida))

    if valida:
        veredicto, interpretacion = _interpretar(primera, segunda, {f.clave: f for f in filas})
    else:
        veredicto, interpretacion = "no válida", advertencias[0]
    return ComparacionResultados(primera, segunda, valida, tuple(advertencias), tuple(filas),
                                 veredicto, interpretacion)


def _fila(clave, nombre, sentido, a, b, valida) -> FilaComparacion:
    if a is None or b is None:
        return FilaComparacion(clave, nombre, a, b, None, None, INFORMATIVA)
    diferencia = b - a
    porcentaje = None if a == 0 else diferencia / a * 100
    if isclose(a, b, rel_tol=1e-9, abs_tol=1e-9):
        juicio = SIN_CAMBIO
    elif sentido == 0 or not valida:
        juicio = INFORMATIVA
    else:
        juicio = MEJORO if (diferencia * sentido) > 0 else EMPEORO
    return FilaComparacion(clave, nombre, a, b, diferencia, porcentaje, juicio)


def _fila_factible(a: MetricasEjecucion, b: MetricasEjecucion, valida: bool) -> FilaComparacion:
    if a.factible == b.factible:
        juicio = SIN_CAMBIO
    elif not valida:
        juicio = INFORMATIVA
    else:
        juicio = MEJORO if b.factible else EMPEORO
    return FilaComparacion("factible", "Factible", a.factible, b.factible, None, None, juicio)


def _filas_violaciones(a: MetricasEjecucion, b: MetricasEjecucion, valida: bool) -> list[FilaComparacion]:
    reglas = sorted(set(a.violaciones) | set(b.violaciones))
    return [
        _fila(f"violaciones:{regla}", f"  Violaciones {regla}", -1,
              a.violaciones.get(regla, 0), b.violaciones.get(regla, 0), valida)
        for regla in reglas
    ]


def _interpretar(a: MetricasEjecucion, b: MetricasEjecucion, filas: dict[str, FilaComparacion]) -> tuple[str, str]:
    """Texto que explica el resultado sin declarar una solución globalmente mejor solo por su costo."""
    de, con = b.etiqueta, a.etiqueta
    if a.factible != b.factible:
        if b.factible:
            return "mejoró", f"{de} es factible y {con} tiene conflictos duros: {de} es mejor."
        return "empeoró", (f"{de} tiene conflictos duros y {con} no: {de} es peor, "
                           "aunque otras métricas puedan parecer mejores.")

    mejoras = [_frase(filas[c], de, con) for c in _DECISIVAS if filas[c].juicio == MEJORO]
    empeoras = [_frase(filas[c], de, con) for c in _DECISIVAS if filas[c].juicio == EMPEORO]
    if not mejoras and not empeoras:
        return "sin cambios", (f"{de} y {con} coinciden en cobertura, costo, retraso y violaciones: "
                               "el resultado no cambió.")
    if mejoras and not empeoras:
        return "mejoró", f"{de} mejora a {con}: " + "; ".join(mejoras) + "."
    if empeoras and not mejoras:
        return "empeoró", f"{de} es peor que {con}: " + "; ".join(empeoras) + "."

    aptitud = filas["aptitud"]
    cierre = (f"La aptitud {'mejora' if aptitud.juicio == MEJORO else 'empeora' if aptitud.juicio == EMPEORO else 'no cambia'}"
              " porque pondera estas métricas, pero no se puede afirmar que una solución sea "
              "globalmente mejor solo por su costo.")
    return "intercambio", (f"{de} mejora en: " + "; ".join(mejoras) + ". "
                           f"A cambio empeora en: " + "; ".join(empeoras) + ". " + cierre)


def _frase(fila: FilaComparacion, de: str, con: str) -> str:
    a, b = fila.primera, fila.segunda
    porcentaje = f" ({abs(fila.porcentaje):.2f} %)" if fila.porcentaje is not None else ""
    if fila.clave == "asignadas":
        return f"asigna {int(b)} actividades en vez de {int(a)}"
    if fila.clave == "costo":
        accion = "reduce" if b < a else "aumenta"
        return f"{accion} el costo en {abs(fila.diferencia):,.2f}{porcentaje}"
    if fila.clave == "horas_retraso":
        accion = "reduce" if b < a else "aumenta"
        return f"{accion} el retraso en {abs(fila.diferencia):,.2f} h{porcentaje}"
    return f"{'reduce' if b < a else 'aumenta'} las violaciones de {int(a)} a {int(b)}"


def _formato(valor: object, clave: str) -> str:
    if valor is None:
        return "n/d"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if clave == "utilizacion_media":
        return f"{valor * 100:.1f} %"
    if clave in ("asignadas", "pendientes", "recursos_usados") or clave.startswith("violaciones"):
        return f"{int(valor)}"
    return f"{valor:,.2f}"


def _celdas(fila: FilaComparacion) -> tuple[str, str, str, str, str, str]:
    if fila.diferencia is None:
        diferencia = ""
    elif fila.clave == "utilizacion_media":
        diferencia = f"{fila.diferencia * 100:+.1f} pp"
    elif isinstance(fila.diferencia, int):
        diferencia = f"{fila.diferencia:+d}"
    else:
        diferencia = f"{fila.diferencia:+,.2f}"
    if fila.porcentaje is not None and fila.clave != "segundos":
        porcentaje = f"{fila.porcentaje:+.2f}"
    else:
        # Sin porcentaje cuando la base es cero (no se puede calcular) o el tiempo (no es comparable).
        porcentaje = "n/d" if fila.porcentaje is None and fila.diferencia not in (None, 0) else ""
    return (fila.nombre, _formato(fila.primera, fila.clave), _formato(fila.segunda, fila.clave),
            diferencia, porcentaje, fila.juicio)


def como_texto(comparacion: ComparacionResultados) -> str:
    """Tabla lado a lado «primera / segunda / diferencia» con la interpretación al final (RF-09)."""
    a, b = comparacion.primera, comparacion.segunda
    cabecera = ("Métrica", a.etiqueta, b.etiqueta, "Diferencia", "%", "Resultado")
    filas = [cabecera] + [_celdas(fila) for fila in comparacion.filas]
    anchos = [max(len(fila[i]) for fila in filas) for i in range(6)]

    def linea(celdas):
        texto = celdas[0].ljust(anchos[0])
        for celda, ancho in zip(celdas[1:5], anchos[1:5]):
            texto += "  " + celda.rjust(ancho)
        return texto + "  " + celdas[5]

    lineas = [f"ADVERTENCIA: {texto}" for texto in comparacion.advertencias]
    lineas += [""] if lineas else []
    lineas += [linea(cabecera), "-" * len(linea(cabecera))]
    lineas += [linea(celdas) for celdas in filas[1:]]
    lineas += ["", f"Resultado: {comparacion.veredicto}", comparacion.interpretacion]
    return "\n".join(lineas)
