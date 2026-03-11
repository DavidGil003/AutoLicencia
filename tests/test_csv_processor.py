"""
tests/test_csv_processor.py – Tests unitarios para el procesado de CSVs.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from src.csv_processor import procesar_csv
from src.csv_processor import _limpiar_dni, _limpiar_fecha
from src.federation_form import _codigo_dni, _sexo_federacion


@pytest.fixture()
def csv_basico(tmp_path: Path) -> Path:
    """Crea un CSV de ejemplo con separador punto-y-coma."""
    contenido = textwrap.dedent("""\
        Dorsal;Nombre;Apellidos;DNI;Fecha Nacimiento;Domicilio;Provincia;Población;Sexo;Nacionalidad;Lugar Nacimiento;País;CP
        7;Juan;García López;12345678A;15/03/2010;C/ Mayor 1;Valencia;Torrent;M;Española;Torrent;España;46900
        9;María;Fernández Ruiz;87654321B;22/11/2009;Av. Libertad 5;Valencia;Torrent;F;Española;Valencia;España;46900
    """)
    ruta = tmp_path / "equipo_test.csv"
    ruta.write_text(contenido, encoding="utf-8-sig")
    return ruta


@pytest.fixture()
def csv_comas(tmp_path: Path) -> Path:
    """CSV con separador coma y fechas en formato distinto."""
    contenido = textwrap.dedent("""\
        Nombre,Apellidos,DNI,Fecha nacimiento,Sexo
        Pedro,Martínez,11111111C,2010-05-20,Masculino
    """)
    ruta = tmp_path / "equipo_coma.csv"
    ruta.write_text(contenido, encoding="utf-8")
    return ruta


# ── Tests de procesar_csv ─────────────────────────────────────────

def test_procesar_csv_basico(csv_basico: Path) -> None:
    jugadores = procesar_csv(csv_basico)
    assert len(jugadores) == 2

    j1 = jugadores[0]
    assert j1["nombre"] == "Juan"
    assert j1["apellidos"] == "García López"
    assert j1["dni"] == "12345678A"
    assert j1["fecha_nacimiento"] == "15/03/2010"
    assert j1["sexo"] == "M"
    assert j1["codigo_postal"] == "46900"


def test_procesar_csv_defaults(csv_basico: Path) -> None:
    """Los campos nacionalidad y pais deben tener valores por defecto."""
    jugadores = procesar_csv(csv_basico)
    for j in jugadores:
        assert j["nacionalidad"] == "Española"
        assert j["pais"] == "España"


def test_procesar_csv_comas(csv_comas: Path) -> None:
    jugadores = procesar_csv(csv_comas)
    assert len(jugadores) == 1
    assert jugadores[0]["nombre"] == "Pedro"
    assert jugadores[0]["dni"] == "11111111C"
    # Fecha normalizada a DD/MM/YYYY
    assert jugadores[0]["fecha_nacimiento"] == "20/05/2010"


# ── Tests de funciones auxiliares ─────────────────────────────────

def test_limpiar_dni() -> None:
    assert _limpiar_dni("  12345678a  ") == "12345678A"
    assert _limpiar_dni(None) == ""
    assert _limpiar_dni(float("nan")) == ""


def test_limpiar_fecha() -> None:
    assert _limpiar_fecha("15/03/2010") == "15/03/2010"
    assert _limpiar_fecha("2010-03-15") == "15/03/2010"
    assert _limpiar_fecha("") == ""


def test_codigo_dni() -> None:
    assert _codigo_dni("12345678A") == "12345678"
    assert _codigo_dni("X1234567L") == "1234567"
    assert _codigo_dni("") == ""


def test_sexo_federacion() -> None:
    assert _sexo_federacion("Masculino") == "M"
    assert _sexo_federacion("HOMBRE") == "M"
    assert _sexo_federacion("f") == "F"
    assert _sexo_federacion("MUJER") == "F"
    assert _sexo_federacion("M") == "M"
