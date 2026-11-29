"""Menú principal de la consola (RF-11)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from planificador.interfaz.contexto import Contexto
from planificador.interfaz.menu_analisis import (
    analisis_funcional, comparar_resultados, procesamiento_paralelo,
)
from planificador.interfaz.menu_datos import menu_actividades, menu_recursos
from planificador.interfaz.menu_ejecucion import ejecutar_genetico, ejecutar_inicial, validar_planificacion
from planificador.interfaz.menu_escenarios import menu_escenarios
from planificador.interfaz.menu_historial import menu_historial

BIENVENIDA = "Planificador de Recursos (SC-250). Escriba «cancelar» para abandonar una operación."


class Consola:
    """Menú de consola. La entrada y la salida se inyectan para poder probarlo sin teclado."""

    def __init__(
        self,
        entrada: Callable[[str], str] = input,
        salida: Callable[[str], None] = print,
        carpeta_datos: str | Path = "datos",
    ) -> None:
        self.contexto = Contexto(entrada, salida, carpeta_datos)

    def _opciones(self) -> list[tuple[str, str]]:
        return [
            ("escenarios", "Escenarios"), ("recursos", "Recursos"), ("actividades", "Actividades"),
            ("inicial", "Ejecutar algoritmo inicial"), ("genetico", "Optimización genética"),
            ("validar", "Validar planificación"), ("comparar", "Comparación de resultados"),
            ("funcional", "Análisis funcional"), ("paralelo", "Procesamiento paralelo"),
            ("historial", "Historial y persistencia"),
        ]

    def _estado(self) -> str:
        escenario = self.contexto.escenario
        if escenario is None:
            return "MENÚ PRINCIPAL  (escenario activo: ninguno)"
        return (f"MENÚ PRINCIPAL  (escenario activo: {escenario.nombre}, "
                f"{len(escenario.escenario.actividades)} actividades, {len(escenario.escenario.recursos)} recursos"
                + (", con cambios sin guardar" if self.contexto.sin_guardar else "") + ")")

    def ejecutar(self) -> int:
        c = self.contexto
        acciones: dict[str, Callable[[], object]] = {
            "escenarios": lambda: menu_escenarios(c),
            "recursos": lambda: menu_recursos(c),
            "actividades": lambda: menu_actividades(c),
            "inicial": lambda: ejecutar_inicial(c),
            "genetico": lambda: ejecutar_genetico(c),
            "validar": lambda: validar_planificacion(c),
            "comparar": lambda: comparar_resultados(c),
            "funcional": lambda: analisis_funcional(c),
            "paralelo": lambda: procesamiento_paralelo(c),
            "historial": lambda: menu_historial(c),
        }
        c.decir(BIENVENIDA)
        while True:
            try:
                opcion = c.elegir(self._estado(), self._opciones(), salir="Salir")
                if opcion is None:
                    if c.sin_guardar and not c.confirmar("Hay cambios sin guardar en el escenario. ¿Salir de todos modos?"):
                        continue
                    c.decir("Hasta pronto.")
                    return 0
                c.proteger(acciones[opcion])
            except EOFError:        # fin de la entrada: salir sin error
                return 0
            except KeyboardInterrupt:
                c.decir()
                c.decir("Operación interrumpida. Volviendo al menú principal.")
            except Exception as error:   # un fallo inesperado no debe cerrar la demostración
                c.error(f"inesperado ({type(error).__name__}): {error}")
