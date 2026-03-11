"""
csv_processor.py – Lee y normaliza los CSVs exportados del club.

Convierte cada fila del CSV en un diccionario listo para mapear
a los campos del formulario de la federación.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import pandas as pd


# Mapeo: nombre de columna en el CSV del club → clave interna normalizada
_COLUMN_MAP: Dict[str, str] = {
    "Dorsal": "dorsal",
    "Nombre": "nombre",
    "Apellidos": "apellidos",
    "DNI": "dni",
    "Fecha Nacimiento": "fecha_nacimiento",
    "Fecha nacimiento": "fecha_nacimiento",
    "Domicilio": "domicilio",
    "Provincia": "provincia",
    "Población": "poblacion",
    "Poblacion": "poblacion",
    "Sexo": "sexo",
    "Nacionalidad": "nacionalidad",
    "Lugar nacimiento": "lugar_nacimiento",
    "Lugar Nacimiento": "lugar_nacimiento",
    "País": "pais",
    "Pais": "pais",
    "Teléfono": "telefono",
    "Telefono": "telefono",
    "Email": "email",
    "Código Postal": "codigo_postal",
    "Codigo Postal": "codigo_postal",
    "CP": "codigo_postal",
    "Tipo Licencia": "tipo_licencia",
}

# Valores por defecto para campos que la federación requiere
_DEFAULTS: Dict[str, str] = {
    "nacionalidad": "Española",
    "pais": "España",
}


def _normalizar_columnas(df: pd.DataFrame) -> pd.DataFrame:
    """Renombra las columnas del DataFrame según el mapa interno."""
    rename: Dict[str, str] = {}
    for col in df.columns:
        col_stripped = col.strip()
        if col_stripped in _COLUMN_MAP:
            rename[col] = _COLUMN_MAP[col_stripped]
        else:
            rename[col] = col_stripped.lower().replace(" ", "_")
    return df.rename(columns=rename)


def _limpiar_dni(valor: object) -> str:
    """Devuelve el DNI limpio (sin espacios, en mayúsculas)."""
    if pd.isna(valor):
        return ""
    return str(valor).strip().upper()


def _limpiar_fecha(valor: object) -> str:
    """Normaliza la fecha a formato DD/MM/YYYY."""
    if pd.isna(valor):
        return ""
    texto = str(valor).strip()
    try:
        fecha = pd.to_datetime(texto, dayfirst=True)
        return fecha.strftime("%d/%m/%Y")
    except Exception:
        return texto


def _aplicar_defaults(df: pd.DataFrame) -> pd.DataFrame:
    """Rellena campos vacíos con los valores por defecto requeridos."""
    for campo, default in _DEFAULTS.items():
        if campo in df.columns:
            df[campo] = df[campo].apply(lambda v: v if v else default)
        else:
            df[campo] = default
    return df


def procesar_csv(ruta: Path) -> List[Dict[str, str]]:
    """
    Lee un CSV exportado del club y devuelve una lista de diccionarios,
    uno por jugador, con las claves normalizadas.
    """
    df = _leer_csv_auto(ruta)
    df = _normalizar_columnas(df)

    # Limpieza de campos clave
    if "dni" in df.columns:
        df["dni"] = df["dni"].apply(_limpiar_dni)
    if "fecha_nacimiento" in df.columns:
        df["fecha_nacimiento"] = df["fecha_nacimiento"].apply(_limpiar_fecha)

    df = df.fillna("")
    df = _aplicar_defaults(df)

    return df.to_dict(orient="records")


def _leer_csv_auto(ruta: Path) -> pd.DataFrame:
    """Intenta leer el CSV probando los separadores más habituales."""
    for sep in [";", ",", "\t"]:
        try:
            df = pd.read_csv(ruta, sep=sep, encoding="utf-8-sig", dtype=str)
            if len(df.columns) > 1:
                return df
        except Exception:
            continue
    # Último recurso: dejar que pandas detecte el separador
    return pd.read_csv(ruta, dtype=str)
