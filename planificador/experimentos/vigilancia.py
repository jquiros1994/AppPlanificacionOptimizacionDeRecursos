"""Condiciones del equipo durante las mediciones: energía y suspensiones."""

from __future__ import annotations

import os
import threading
from time import perf_counter


def con_corriente() -> bool | None:
    """True con corriente, False con batería, None si no se puede saber. Afecta los tiempos."""
    if os.name != "nt":
        return None
    import ctypes

    class Energia(ctypes.Structure):
        _fields_ = [("linea", ctypes.c_byte), ("bateria", ctypes.c_byte), ("porcentaje", ctypes.c_byte),
                    ("reservado", ctypes.c_byte), ("restante", ctypes.c_ulong), ("total", ctypes.c_ulong)]

    estado = Energia()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(estado)):
        return None
    return {0: False, 1: True}.get(estado.linea)


def mantener_despierto(activo: bool) -> None:
    """En Windows, pide que el equipo no se suspenda mientras corren los experimentos.

    La petición dura lo que dure el proceso y no cambia la configuración de energía.
    No evita la suspensión por cerrar la tapa o por batería crítica: para eso está el Vigilante.
    """
    if os.name != "nt":
        return
    import ctypes

    continuo, sistema_requerido = 0x80000000, 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(continuo | (sistema_requerido if activo else 0))


class Vigilante:
    """Detecta que el equipo se suspendió o se congeló durante una medición.

    Un hilo duerme medio segundo una y otra vez con el mismo reloj que las mediciones. Si
    una pausa dura más que `umbral`, el reloj avanzó sin que el programa corriera: la
    medición que la contiene no sirve. `interrupciones` cuenta esas pausas.
    """

    def __init__(self, intervalo: float = 0.5, umbral: float = 5.0) -> None:
        self._intervalo = intervalo
        self._umbral = umbral
        self._detener = threading.Event()
        self._hilo = threading.Thread(target=self._vigilar, daemon=True)
        self.interrupciones = 0

    def _vigilar(self) -> None:
        anterior = perf_counter()
        while not self._detener.wait(self._intervalo):
            ahora = perf_counter()
            if ahora - anterior > self._umbral:
                self.interrupciones += 1
            anterior = ahora

    def __enter__(self) -> Vigilante:
        self._hilo.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._detener.set()
        self._hilo.join()
