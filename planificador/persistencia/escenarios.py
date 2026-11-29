"""Guardar, cargar y listar escenarios (RF-08 «Cargar»/«Guardar», RF-10)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from planificador.dominio import Escenario, Intervalo, PersistenciaError
from planificador.escenarios import EscenarioGenerado
from planificador.persistencia.archivos import VERSION_ESQUEMA, escribir_json_atomico, leer_json
from planificador.persistencia.serializacion import (
    FormatoInvalido, escenario_a_dict, escenario_desde_dict, huella_escenario,
)

TIPO = "escenario"


@dataclass(frozen=True)
class EscenarioGuardado:
    """Escenario listo para usar en los algoritmos, venga del generador o de un archivo.

    metadatos guarda el origen (por ejemplo la configuración del generador y la semilla)
    para poder repetir el experimento. No interviene en la validación ni en la huella.
    """

    escenario: Escenario
    horizonte: Intervalo | None
    nombre: str
    metadatos: dict[str, Any] = field(default_factory=dict)

    @property
    def huella(self) -> str:
        return huella_escenario(self.escenario, self.horizonte)

    @classmethod
    def desde_generado(cls, generado: EscenarioGenerado, nombre: str | None = None) -> EscenarioGuardado:
        configuracion = generado.configuracion
        metadatos = {
            "origen": "generador",
            "tamano": configuracion.tamano,
            "semilla": configuracion.semilla,
            "fecha_inicio": configuracion.fecha_inicio.isoformat(),
            "dias": configuracion.dias,
            "version_generador": generado.version_generador,
        }
        nombre = nombre or f"{configuracion.tamano}-{configuracion.semilla}"
        return cls(generado.escenario, generado.horizonte, nombre, metadatos)

    def resumen(self) -> dict[str, Any]:
        recursos = self.escenario.recursos.values()
        actividades = self.escenario.actividades.values()
        return {
            "nombre": self.nombre,
            "recursos": len(self.escenario.recursos),
            "recursos_activos": sum(r.esta_activo for r in recursos),
            "actividades": len(self.escenario.actividades),
            "dependencias": sum(len(a.dependencias) for a in actividades),
            "horizonte": (f"{self.horizonte.inicio:%Y-%m-%d %H:%M} - {self.horizonte.fin:%Y-%m-%d %H:%M}"
                          if self.horizonte else None),
            **{k: v for k, v in self.metadatos.items() if k in ("origen", "tamano", "semilla")},
        }


def escenario_a_documento(fuente: EscenarioGuardado | EscenarioGenerado) -> dict[str, Any]:
    guardado = como_guardado(fuente)
    return {
        "tipo": TIPO,
        "version_esquema": VERSION_ESQUEMA,
        "nombre": guardado.nombre,
        "guardado_en": datetime.now().isoformat(timespec="seconds"),
        "metadatos": guardado.metadatos,
        "huella": guardado.huella,
        **escenario_a_dict(guardado.escenario, guardado.horizonte),
    }


def escenario_desde_documento(datos: dict[str, Any], ruta: object = "") -> EscenarioGuardado:
    """Valida el documento completo; ante cualquier error lanza PersistenciaError y no devuelve nada."""
    try:
        escenario, horizonte = escenario_desde_dict(datos)
        nombre = datos.get("nombre") or Path(str(ruta)).stem or "escenario"
        metadatos = datos.get("metadatos") or {}
        if not isinstance(nombre, str) or not isinstance(metadatos, dict):
            raise FormatoInvalido("nombre/metadatos", "tipo de dato inválido")
    except FormatoInvalido as error:
        raise PersistenciaError(ruta, f"{error.contexto}: {error.motivo}") from error
    return EscenarioGuardado(escenario, horizonte, nombre, metadatos)


def guardar_escenario(ruta: str | Path, fuente: EscenarioGuardado | EscenarioGenerado) -> Path:
    return escribir_json_atomico(ruta, escenario_a_documento(fuente))


def cargar_escenario(ruta: str | Path) -> EscenarioGuardado:
    """Devuelve el escenario solo si todo el archivo es válido.

    Quien lo llama conserva su escenario activo hasta recibir el nuevo, así un
    archivo inválido nunca reemplaza datos correctos (RF-08).
    """
    return escenario_desde_documento(leer_json(ruta, TIPO), ruta)


def cargar_o_generar(
    archivo: str | Path | None = None, tamano: str = "pequeno", semilla: int = 2026,
) -> EscenarioGuardado:
    """Escenario de un archivo o, sin archivo, generado con el tamaño y la semilla indicados."""
    if archivo is not None:
        return cargar_escenario(archivo)
    from planificador.escenarios import ConfiguracionEscenario, generar_escenario
    return EscenarioGuardado.desde_generado(
        generar_escenario(ConfiguracionEscenario(tamano=tamano, semilla=semilla)),
    )


def listar_escenarios(carpeta: str | Path) -> list[dict[str, Any]]:
    """Resumen de cada archivo de la carpeta. Los dañados aparecen con su error, sin interrumpir."""
    resultado = []
    for ruta in sorted(Path(carpeta).glob("*.json")):
        try:
            datos = leer_json(ruta, TIPO)
            resultado.append({
                "archivo": ruta.name,
                "nombre": datos.get("nombre", ruta.stem),
                "guardado_en": datos.get("guardado_en"),
                "recursos": len(datos.get("recursos", [])),
                "actividades": len(datos.get("actividades", [])),
                "estado": "ok",
            })
        except PersistenciaError as error:
            resultado.append({"archivo": ruta.name, "estado": "dañado", "error": error.motivo})
    return resultado


def como_guardado(fuente: EscenarioGuardado | EscenarioGenerado) -> EscenarioGuardado:
    if isinstance(fuente, EscenarioGuardado):
        return fuente
    if isinstance(fuente, EscenarioGenerado):
        return EscenarioGuardado.desde_generado(fuente)
    raise TypeError("se esperaba EscenarioGuardado o EscenarioGenerado")
