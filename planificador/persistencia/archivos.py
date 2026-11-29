"""Lectura y escritura segura de archivos JSON."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from planificador.dominio.excepciones import PersistenciaError

VERSION_ESQUEMA = 1


def escribir_json_atomico(ruta: str | os.PathLike, datos: dict) -> Path:
    """Escribe en un temporal de la misma carpeta y lo renombra al final.

    Si algo falla, el archivo anterior queda intacto y no aparece un archivo a medias
    (RF-10: guardar de forma consistente). Codificación UTF-8 sin BOM.
    """
    destino = Path(ruta)
    try:
        texto = json.dumps(datos, ensure_ascii=False, indent=2, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise PersistenciaError(destino, f"los datos no se pueden guardar como JSON: {error}") from error

    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporal = tempfile.mkstemp(dir=destino.parent, prefix=".tmp-", suffix=".json")
    except OSError as error:
        raise PersistenciaError(destino, f"no se pudo escribir: {error}") from error
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as archivo:
            archivo.write(texto + "\n")
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(temporal, destino)
    except OSError as error:
        Path(temporal).unlink(missing_ok=True)
        raise PersistenciaError(destino, f"no se pudo escribir: {error}") from error
    return destino


def leer_json(ruta: str | os.PathLike, tipo: str) -> dict:
    """Lee un archivo del sistema y comprueba su tipo y versión de esquema."""
    origen = Path(ruta)
    try:
        texto = origen.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise PersistenciaError(origen, "el archivo no existe") from None
    except (OSError, UnicodeDecodeError) as error:
        raise PersistenciaError(origen, f"no se pudo leer: {error}") from error
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as error:
        raise PersistenciaError(
            origen, f"el archivo está dañado: JSON inválido en la línea {error.lineno}",
        ) from error
    if not isinstance(datos, dict):
        raise PersistenciaError(origen, "el contenido debe ser un objeto JSON")
    if datos.get("tipo") != tipo:
        raise PersistenciaError(origen, f"se esperaba un archivo de tipo '{tipo}', no '{datos.get('tipo')}'")
    if datos.get("version_esquema") != VERSION_ESQUEMA:
        raise PersistenciaError(
            origen, f"versión de esquema no compatible: {datos.get('version_esquema')!r} "
                    f"(se admite {VERSION_ESQUEMA})",
        )
    return datos
