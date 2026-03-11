"""
federation_form.py – Rellena el formulario de preinscripción de licencias
en la intranet FFCV usando Playwright.

Encapsula la lógica en FormularioFederacion con soporte para dry_run y
pausa antes del submit.
"""

from __future__ import annotations

import os
from typing import Callable, Dict

from dotenv import load_dotenv
from playwright.async_api import Page

load_dotenv()

LogCallback = Callable[[str], None]


# ══════════════════════════════════════════════════════════════════
#  Helpers de formulario
# ══════════════════════════════════════════════════════════════════

async def _rellenar_campo(page: Page, label: str, valor: str) -> None:
    """Rellena un campo de texto buscándolo por label con fallback CSS."""
    if not valor:
        return
    campo = page.get_by_label(label, exact=False)
    if await campo.count():
        await campo.fill(valor)
        return
    label_slug = label.lower().replace(" ", "")
    fb = page.locator(
        f"input[name*='{label_slug}'], "
        f"input[id*='{label_slug}'], "
        f"input[placeholder*='{label}']"
    )
    if await fb.count():
        await fb.first.fill(valor)


async def _seleccionar_campo(page: Page, label: str, valor: str) -> None:
    """Selecciona una opción en un <select> por label con fallback CSS."""
    if not valor:
        return
    campo = page.get_by_label(label, exact=False)
    if await campo.count():
        await campo.select_option(label=valor)
        return
    label_slug = label.lower().replace(" ", "")
    fb = page.locator(
        f"select[name*='{label_slug}'], select[id*='{label_slug}']"
    )
    if await fb.count():
        await fb.first.select_option(label=valor)


async def _seleccionar_select(
    page: Page, label_primary: str, fallback_sel: str, option_label: str
) -> None:
    """Selecciona una opción en un select buscando por label y luego por CSS."""
    campo = page.get_by_label(label_primary, exact=False)
    if await campo.count():
        await campo.select_option(label=option_label)
        return
    fb = page.locator(fallback_sel)
    if await fb.count():
        await fb.first.select_option(label=option_label)


async def _check_radio(
    page: Page, label_primary: str, fallback_sel: str
) -> None:
    """Marca un radio/checkbox por label o fallback CSS."""
    campo = page.get_by_label(label_primary, exact=False)
    if await campo.count():
        await campo.check()
        return
    fb = page.locator(fallback_sel)
    if await fb.count():
        await fb.first.check()


# ══════════════════════════════════════════════════════════════════
#  Utilidades de datos
# ══════════════════════════════════════════════════════════════════

def _codigo_dni(dni: str) -> str:
    """Extrae la parte numérica del DNI: '12345678A' → '12345678'."""
    return "".join(c for c in dni if c.isdigit())


def _sexo_federacion(sexo: str) -> str:
    """Normaliza el sexo al formato esperado por la federación (M/F)."""
    s = sexo.strip().upper()
    if s in ("M", "MASCULINO", "HOMBRE", "H"):
        return "M"
    if s in ("F", "FEMENINO", "MUJER"):
        return "F"
    return s


# ══════════════════════════════════════════════════════════════════
#  Clase principal
# ══════════════════════════════════════════════════════════════════

class FormularioFederacion:
    """Gestiona la navegación y rellenado del formulario FFCV."""

    def __init__(
        self,
        *,
        dry_run: bool = False,
        pause_before_submit: bool = False,
    ) -> None:
        self.dry_run = dry_run
        self.pause_before_submit = pause_before_submit

    # ── URL de inscripción ───────────────────────────────────────

    @staticmethod
    def _url_inscripcion() -> str:
        base = os.getenv("FED_BASE_URL", "https://intranet.ffcv.es").rstrip("/")
        cod = os.getenv("FED_COD_PRIMARIA", "1")
        prim = os.getenv("FED_PRIMTEXT", "TORRENT+C.F.")
        ins = os.getenv("FED_INSCRIPCION", "1")
        eq = os.getenv("FED_CODIGO_EQUIPO", "12345")
        return (
            f"{base}/nfg/NPcd/NFG_GC_InscripcionLicencia"
            f"?cod_primaria={cod}&primtext={prim}"
            f"&inscripcion={ins}&codigo_equipo={eq}"
        )

    # ── Opciones fijas ───────────────────────────────────────────

    async def _seleccionar_opciones_iniciales(self, page: Page) -> None:
        """Selecciona las opciones fijas del formulario."""
        # ¿Es jugador? → Sí
        await _seleccionar_select(
            page, "¿Es jugador?",
            "select[name*='jugador'], select[id*='jugador']", "Sí",
        )
        # Nacional
        await _check_radio(
            page, "Nacional",
            "input[type='radio'][value*='nacional'], input[type='radio'][value='N']",
        )
        # ¿Extranjero? → No
        await _seleccionar_select(
            page, "¿Extranjero?",
            "select[name*='extranjero'], select[id*='extranjero']", "No",
        )
        # ¿Jugado federado con anterioridad? → No
        await _seleccionar_select(
            page, "anterioridad",
            "select[name*='anterioridad'], select[id*='anterioridad']", "No",
        )
        # Federación → FFCV
        await _seleccionar_select(
            page, "Federación",
            "select[name*='federacion'], select[id*='federacion']",
            "Federación de Futbol de la Comunitat Valenciana",
        )
        await page.wait_for_timeout(300)

    # ── Datos del jugador ────────────────────────────────────────

    async def _rellenar_datos_jugador(
        self, page: Page, jugador: Dict[str, str],
    ) -> None:
        """Rellena todos los campos de datos personales."""
        dni = jugador.get("dni", "")

        await _rellenar_campo(page, "DNI", dni)
        await _rellenar_campo(page, "Código DNI", _codigo_dni(dni))
        await page.wait_for_timeout(800)  # Carga automática tras DNI

        await _seleccionar_campo(page, "Tipo de licencia", jugador.get("tipo_licencia", ""))
        await _rellenar_campo(page, "Nombre", jugador.get("nombre", ""))
        await _rellenar_campo(page, "Apellidos", jugador.get("apellidos", ""))
        await _rellenar_campo(page, "Domicilio", jugador.get("domicilio", ""))

        await _seleccionar_campo(page, "Provincia", jugador.get("provincia", ""))
        await page.wait_for_timeout(500)  # Provincia carga poblaciones

        await _seleccionar_campo(page, "Población", jugador.get("poblacion", ""))
        await _rellenar_campo(page, "Código Postal", jugador.get("codigo_postal", ""))

        await _seleccionar_campo(page, "Sexo", _sexo_federacion(jugador.get("sexo", "")))
        await _seleccionar_campo(page, "Nacionalidad", jugador.get("nacionalidad", "Española"))
        await _rellenar_campo(page, "Fecha nacimiento", jugador.get("fecha_nacimiento", ""))
        await _rellenar_campo(page, "Lugar nacimiento", jugador.get("lugar_nacimiento", ""))
        await _seleccionar_campo(page, "País", jugador.get("pais", "España"))

    # ── Submit / Guardar ─────────────────────────────────────────

    async def _submit(self, page: Page, log: LogCallback) -> None:
        """Pulsa Guardar/Aceptar salvo en dry_run o pause."""
        if self.pause_before_submit:
            log("  ⏸ Pausado antes del submit – inspección manual con Playwright Inspector.")
            await page.pause()

        if self.dry_run:
            log("  ⏭ DRY-RUN: se omite el click en Guardar.")
            return

        guardar = page.get_by_role("button", name="Guardar")
        if not await guardar.count():
            guardar = page.get_by_role("button", name="Aceptar")
        if not await guardar.count():
            guardar = page.locator("button[type='submit'], input[type='submit']")

        if await guardar.count():
            await guardar.first.click()
            await page.wait_for_load_state("networkidle")
        else:
            log("  ⚠ No se encontró botón de guardar/enviar.")

        await page.wait_for_timeout(500)

    # ── Método público ───────────────────────────────────────────

    async def rellenar(
        self,
        page: Page,
        jugador: Dict[str, str],
        log: LogCallback,
    ) -> None:
        """Navega al formulario, lo rellena y opcionalmente lo envía."""
        await page.goto(self._url_inscripcion(), wait_until="domcontentloaded")
        await page.wait_for_load_state("networkidle")

        await self._seleccionar_opciones_iniciales(page)
        await self._rellenar_datos_jugador(page, jugador)
        await self._submit(page, log)
