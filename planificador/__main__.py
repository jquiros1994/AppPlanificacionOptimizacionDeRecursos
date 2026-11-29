"""Punto de entrada: python -m planificador

Lleva la protección `if __name__ == "__main__"` que Windows exige para el procesamiento
paralelo: cada proceso nuevo importa este módulo y no debe abrir otro menú.
"""

import sys


def configurar_salida() -> None:
    """Salida en UTF-8 para que los símbolos y las tildes no fallen con una consola o archivo en cp1252."""
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    from planificador.interfaz.consola import Consola

    configurar_salida()
    return Consola().ejecutar()


if __name__ == "__main__":
    sys.exit(main())
