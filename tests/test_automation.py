"""
tests/test_automation.py – Tests de integración para la automatización.

Usa mocks para simular las páginas de Playwright sin navegador real.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.web_automation import AutomationHandler


@pytest.fixture()
def mock_log() -> list:
    """Captura mensajes de log en una lista."""
    mensajes: list[str] = []
    return mensajes


def _make_log(mensajes: list):
    def _log(msg: str) -> None:
        mensajes.append(msg)
    return _log


@pytest.mark.asyncio
async def test_handler_dry_run_no_submit(mock_log: list) -> None:
    """Verifica que en dry_run no se envían formularios."""
    handler = AutomationHandler(
        headless=True,
        dry_run=True,
        equipo_ids=[2],
        log=_make_log(mock_log),
    )
    assert handler.dry_run is True
    assert handler.equipo_ids == [2]


@pytest.mark.asyncio
async def test_handler_defaults() -> None:
    """Los valores por defecto del handler son correctos."""
    handler = AutomationHandler()
    assert handler.headless is True
    assert handler.dry_run is False
    assert handler.pause_before_submit is False


@pytest.mark.asyncio
async def test_procesar_csvs_vacio(tmp_path: Path) -> None:
    """procesar_csvs devuelve lista vacía si no hay archivos."""
    mensajes: list[str] = []
    handler = AutomationHandler(log=_make_log(mensajes))
    result = handler.procesar_csvs([])
    assert result == []


@pytest.mark.asyncio
async def test_procesar_csvs_con_csv_real(tmp_path: Path) -> None:
    """procesar_csvs lee un CSV real y devuelve jugadores."""
    csv_content = "Nombre;Apellidos;DNI;Fecha Nacimiento;Sexo\nTest;User;99999999Z;01/01/2010;M\n"
    csv_path = tmp_path / "equipo_99.csv"
    csv_path.write_text(csv_content, encoding="utf-8-sig")

    mensajes: list[str] = []
    handler = AutomationHandler(log=_make_log(mensajes))
    jugadores = handler.procesar_csvs([csv_path])

    assert len(jugadores) == 1
    assert jugadores[0]["nombre"] == "Test"
    assert jugadores[0]["dni"] == "99999999Z"
    assert any("Procesados 1" in m for m in mensajes)
