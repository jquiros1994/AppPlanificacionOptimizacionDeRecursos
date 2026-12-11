"""Experimentos reproducibles para los resultados y el artículo (calidad y rendimiento)."""

from planificador.experimentos.calidad import experimento_calidad, resumir
from planificador.experimentos.rendimiento import experimento_paralelo

__all__ = ["experimento_calidad", "experimento_paralelo", "resumir"]
