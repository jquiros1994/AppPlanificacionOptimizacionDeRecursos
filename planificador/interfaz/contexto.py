"""Estado de la sesión y entrada/salida de la consola.

La entrada y la salida son funciones inyectables: en el programa son input() y print(),
en las pruebas, un guion de respuestas. Así toda la lógica del menú se prueba sin teclado.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from planificador.dominio import PlanificadorError, ValidacionError
from planificador.interfaz.entrada import Conversor, a_si_no
from planificador.persistencia import EscenarioGuardado, RepositorioEjecuciones


class ErrorDeUso(PlanificadorError):
    """El usuario pidió algo que no se puede hacer ahora (por ejemplo, sin un escenario cargado)."""


class Cancelado(Exception):
    """El usuario escribió «cancelar» para abandonar la operación en curso."""


class Contexto:
    """Escenario activo, historial y operaciones de entrada y salida."""

    def __init__(
        self,
        entrada: Callable[[str], str] = input,
        salida: Callable[[str], None] = print,
        carpeta_datos: str | Path = "datos",
    ) -> None:
        self._entrada = entrada
        self._salida = salida
        self.carpeta_datos = Path(carpeta_datos)
        self.carpeta_escenarios = self.carpeta_datos / "escenarios"
        self.ejemplo = self.carpeta_datos / "escenario_ejemplo.json"
        self.historial = RepositorioEjecuciones(self.carpeta_datos / "ejecuciones")
        self.escenario: EscenarioGuardado | None = None
        self.sin_guardar = False

    # --- Salida ---------------------------------------------------------------

    def decir(self, texto: str = "") -> None:
        self._salida(texto)

    def error(self, mensaje: object) -> None:
        self._salida(f"Error: {mensaje}")

    # --- Entrada --------------------------------------------------------------

    def preguntar(self, texto: str) -> str:
        """Una línea sin espacios sobrantes. «cancelar» abandona la operación; el fin de la entrada sale."""
        respuesta = self._entrada(f"{texto}: ").strip()
        if respuesta.lower() == "cancelar":
            raise Cancelado
        return respuesta

    def pedir(self, etiqueta: str, convertir: Conversor, actual: object = None, *, opcional: bool = False):
        """Pregunta hasta recibir un valor válido. Enter conserva `actual`; si es opcional, devuelve None."""
        sugerencia = f" [{actual}]" if actual is not None else (" (opcional)" if opcional else "")
        while True:
            texto = self.preguntar(f"{etiqueta}{sugerencia}")
            if texto == "":
                if actual is not None:
                    return actual
                if opcional:
                    return None
            try:
                return convertir(texto)
            except ValidacionError as error:
                self.error(f"{error}. Intente de nuevo o escriba «cancelar».")

    def confirmar(self, pregunta: str) -> bool:
        while True:
            try:
                return a_si_no(self.preguntar(f"{pregunta} (s/n)"))
            except ValidacionError as error:
                self.error(error.motivo)

    def elegir(self, titulo: str, opciones: Sequence[tuple[str, str]], *, salir: str = "Volver") -> str | None:
        """Muestra un menú numerado y devuelve la clave elegida, o None para volver."""
        while True:
            self.decir()
            self.decir(titulo)
            for numero, (_, texto) in enumerate(opciones, 1):
                self.decir(f"  {numero}. {texto}")
            self.decir(f"  0. {salir}")
            respuesta = self.preguntar("Opción")
            if respuesta == "0":
                return None
            if respuesta.isdigit() and 1 <= int(respuesta) <= len(opciones):
                return opciones[int(respuesta) - 1][0]
            self.error("opción no válida")

    def proteger(self, accion: Callable[[], object]) -> None:
        """Ejecuta una acción del menú. Un error de validación o de uso se muestra y el programa continúa."""
        try:
            accion()
        except Cancelado:
            self.decir("Operación cancelada.")
        except PlanificadorError as error:
            self.error(error)

    # --- Escenario activo -------------------------------------------------------

    def requerir_escenario(self) -> EscenarioGuardado:
        if self.escenario is None:
            raise ErrorDeUso("Debe cargar o generar un escenario")
        return self.escenario

    def activar(self, escenario: EscenarioGuardado) -> None:
        self.escenario = escenario
        self.sin_guardar = False

    def puede_reemplazar_escenario(self) -> bool:
        """Antes de descartar el escenario activo, avisa si tiene cambios sin guardar."""
        if self.escenario is not None and self.sin_guardar:
            return self.confirmar("El escenario activo tiene cambios sin guardar. ¿Descartarlos?")
        return True

    def avisar_operacion_larga(self, descripcion: str) -> None:
        self.decir(f"Procesando: {descripcion}. Esto puede tardar...")
