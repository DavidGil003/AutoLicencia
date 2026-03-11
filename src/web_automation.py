"""
web_automation.py – Orquestador de automatización con Playwright.

Coordina: login club → descarga CSVs → procesado → login FFCV → inscripción.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional

from dotenv import load_dotenv
from playwright.async_api import (
    Page,
    async_playwright,
)

from src.csv_processor import procesar_csv
from src.federation_form import FormularioFederacion

load_dotenv()

# ── Tipos ────────────────────────────────────────────────────────
LogCallback = Callable[[str], None]

# ── Rutas ────────────────────────────────────────────────────────
def get_base_dir() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

_PROJECT_ROOT = get_base_dir()
DOWNLOADS_DIR = _PROJECT_ROOT / "downloads"
SCREENSHOTS_DIR = _PROJECT_ROOT / "screenshots"


# ══════════════════════════════════════════════════════════════════
#  Utilidades de configuración
# ══════════════════════════════════════════════════════════════════

def _env(var: str) -> str:
    """Obtiene una variable de entorno obligatoria o lanza error claro."""
    value = os.getenv(var)
    if not value:
        raise EnvironmentError(f"Variable de entorno '{var}' no definida en .env")
    return value


def _env_opt(var: str, default: str = "") -> str:
    """Obtiene una variable de entorno opcional con valor por defecto."""
    return os.getenv(var, default)


def _equipo_ids_from_env() -> List[int]:
    """Lee EQUIPO_IDS del .env y devuelve lista de enteros."""
    raw = os.getenv("EQUIPO_IDS", "2")
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


# ══════════════════════════════════════════════════════════════════
#  Helpers genéricos de Playwright
# ══════════════════════════════════════════════════════════════════

async def _encontrar_y_rellenar(page: Page, label: str, fallback_sel: str, valor: str) -> None:
    """Rellena un input buscando primero por label y luego por selector CSS."""
    campo = page.get_by_label(label, exact=False)
    if await campo.count():
        await campo.fill(valor)
    else:
        fb = page.locator(fallback_sel)
        if await fb.count():
            await fb.first.fill(valor)


async def _encontrar_y_click(page: Page, label: str, fallback_sel: str) -> bool:
    """Click en un botón buscando por role y luego por CSS. Devuelve True si tuvo éxito."""
    btn = page.get_by_role("button", name=label)
    if await btn.count():
        await btn.click()
        return True
    fb = page.locator(fallback_sel)
    if await fb.count():
        await fb.first.click()
        return True
    return False


# ══════════════════════════════════════════════════════════════════
#  AutomationHandler – clase principal
# ══════════════════════════════════════════════════════════════════

class AutomationHandler:
    """Encapsula todo el flujo de automatización con estado compartido."""

    def __init__(
        self,
        *,
        headless: bool = True,
        dry_run: bool = False,
        pause_before_submit: bool = False,
        equipo_ids: Optional[List[int]] = None,
        log: Optional[LogCallback] = None,
    ) -> None:
        self.headless = headless
        self.dry_run = dry_run
        self.pause_before_submit = pause_before_submit
        # Guardamos equipo_ids como opcional—puede ser None para forzar scraping
        self._equipo_ids_explicit: Optional[List[int]] = equipo_ids
        self.equipo_ids: List[int] = equipo_ids if equipo_ids is not None else []
        self.equipo_nombres: Dict[int, str] = {}  # Nuevo: mapeo ID -> Nombre
        self.log: LogCallback = log or print
        # Se asignan al iniciar el navegador
        self._browser = None
        self._context = None

    # ── Ciclo de vida del navegador ──────────────────────────────

    async def _launch_browser(self, pw):
        try:
            self._browser = await pw.chromium.launch(headless=self.headless, channel="chrome")
        except Exception:
            self._browser = await pw.chromium.launch(headless=self.headless, channel="msedge")
        self._context = await self._browser.new_context(
            accept_downloads=True,
            locale="es-ES",
        )
        return await self._context.new_page()

    async def _close_browser(self) -> None:
        if self._browser:
            await self._browser.close()
            self._browser = None

    # ── Login Club ───────────────────────────────────────────────

    async def login_club(self, page: Page) -> None:
        """Inicia sesión en el panel de gestión del club."""
        base = _env("CLUB_BASE_URL").rstrip("/")
        login_url = f"{base}/index.php"

        self.log(f"Navegando al login del club: {login_url}")
        await page.goto(login_url, wait_until="domcontentloaded")

        await _encontrar_y_rellenar(
            page, "Usuario", "input[name='usuario']", _env("CLUB_USERNAME"),
        )
        await _encontrar_y_rellenar(
            page, "Contraseña", "input[name='password']", _env("CLUB_PASSWORD"),
        )

        clicked = await _encontrar_y_click(page, "Entrar", "input[type='submit']")
        if not clicked:
            raise RuntimeError("No se encontró el botón de login del club")

        await page.wait_for_load_state("networkidle")
        self.log("Login en el club completado.")

    # ── Login Federación ─────────────────────────────────────────

    async def login_federacion(self, page: Page) -> None:
        """Inicia sesión en la intranet de la FFCV."""
        base = _env("FED_BASE_URL").rstrip("/")
        login_url = f"{base}/nfg/login"

        self.log(f"Navegando al login de la federación: {login_url}")
        await page.goto(login_url, wait_until="domcontentloaded")

        await _encontrar_y_rellenar(
            page, "Usuario", "input[name='login']", _env("FED_USERNAME"),
        )
        await _encontrar_y_rellenar(
            page, "Contraseña", "input[name='clave']", _env("FED_PASSWORD"),
        )

        clicked = await _encontrar_y_click(
            page, "Entrar", "input[type='submit'], button[type='submit']",
        )
        if not clicked:
            raise RuntimeError("No se encontró el botón de login de la federación")

        await page.wait_for_load_state("networkidle")
        self.log("Login en la federación completado.")

    # ── Descarga de CSVs ─────────────────────────────────────────

    async def _descargar_csv_equipo(self, page: Page, equipo_id: int, nombre_equipo: Optional[str] = None) -> Optional[Path]:
        """Descarga el archivo Excel de un equipo concreto."""
        base = _env("CLUB_BASE_URL").rstrip("/")
        url = f"{base}/index.php?p=equipos&id_equipo={equipo_id}"
        
        nombre_file = nombre_equipo if nombre_equipo else f"equipo_{equipo_id}"
        # Sanitizar nombre de archivo
        for char in '<>:"/\\|?*':
            nombre_file = nombre_file.replace(char, "")

        self.log(f"Navegando al equipo {nombre_file} ({equipo_id})...")
        await page.goto(url, wait_until="domcontentloaded")
        await page.wait_for_load_state("networkidle")

        # Buscar botón Exportar (por texto, acepta variantes)
        export_btn = page.locator("button:has-text('Exportar'), a:has-text('Exportar')")
        if not await export_btn.count():
            self.log(f"⚠ No se encontró botón de exportar para equipo {equipo_id}.")
            return None

        await export_btn.first.click()
        await page.wait_for_timeout(700)

        # Opción Excel en el menú desplegable
        excel_opt = page.locator("a:has-text('Excel'), button:has-text('Excel'), li:has-text('Excel')")
        if not await excel_opt.count():
            excel_opt = page.get_by_role("menuitem", name="Excel")
        if not await excel_opt.count():
            self.log(f"⚠ No se encontró opción Excel para equipo {equipo_id}.")
            return None

        self.log(f"  Descargando Excel de {nombre_file}...")
        async with page.expect_download(timeout=30_000) as dl_info:
            await excel_opt.first.click()
        download = await dl_info.value

        # Extraer extensión real del archivo descargado
        original_name = download.suggested_filename or f"{nombre_file}.xlsx"
        ext = Path(original_name).suffix or ".xlsx"
        dest = DOWNLOADS_DIR / f"{nombre_file}{ext}"
        await download.save_as(str(dest))
        self.log(f"  Archivo descargado \u2192 {dest.name}")
        return dest

    async def scrape_equipos(self, page: Page) -> Dict[int, str]:
        """Obtiene el mapeo de ID -> Nombre de los equipos navegando por el menú."""
        base = _env("CLUB_BASE_URL").rstrip("/")
        equipos_url = f"{base}/index.php?p=equipos"

        self.log(f"Navegando a equipos para extraer nombres: {equipos_url}")
        await page.goto(equipos_url, wait_until="domcontentloaded")
        
        await page.wait_for_timeout(1500)

        enlaces = page.locator("a[href*='id_equipo=']")
        count = await enlaces.count()
        mapeo: Dict[int, str] = {}

        self.log(f"Encontrados {count} enlaces con id_equipo en la página.")

        for i in range(count):
            el = enlaces.nth(i)
            href = await el.get_attribute("href")
            texto = await el.text_content()
            
            if href and "id_equipo=" in href:
                try:
                    eid_str = href.split("id_equipo=")[-1].split("&")[0].strip()
                    eid = int(eid_str)
                    nombre = texto.strip() if texto else f"Equipo_{eid}"
                    if eid not in mapeo:
                        mapeo[eid] = nombre
                except ValueError:
                    self.log(f"  Ignorando href no parseable: {href}")
        
        self.log(f"Equipos extraídos: {list(mapeo.values())}")
        return mapeo

    async def descargar_csvs(self, page: Page) -> List[Path]:
        """Descarga el Excel de cada equipo configurado."""
        DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        rutas: List[Path] = []
        for eid in self.equipo_ids:
            try:
                nombre = self.equipo_nombres.get(eid)
                ruta = await self._descargar_csv_equipo(page, eid, nombre)
                if ruta:
                    rutas.append(ruta)
            except Exception as exc:
                self.log(f"✖ Error descargando equipo {eid}: {exc}")
        return rutas

    # ── Procesado de CSVs ────────────────────────────────────────

    def procesar_csvs(self, rutas: List[Path]) -> List[Dict[str, str]]:
        """Lee todos los CSVs y devuelve la lista unificada de jugadores."""
        todos: List[Dict[str, str]] = []
        for ruta in rutas:
            try:
                jugadores = procesar_csv(ruta)
                self.log(f"Procesados {len(jugadores)} jugadores de {ruta.name}")
                todos.extend(jugadores)
            except Exception as exc:
                self.log(f"✖ Error procesando {ruta.name}: {exc}")
        return todos

    # ── Inscripción en la federación ─────────────────────────────

    async def inscribir_jugadores(
        self, page: Page, jugadores: List[Dict[str, str]],
    ) -> None:
        """Rellena el formulario de preinscripción para cada jugador."""
        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

        formulario = FormularioFederacion(
            dry_run=self.dry_run,
            pause_before_submit=self.pause_before_submit,
        )
        total = len(jugadores)

        for idx, jugador in enumerate(jugadores, start=1):
            nombre = f"{jugador.get('nombre', '')} {jugador.get('apellidos', '')}".strip()
            self.log(f"[{idx}/{total}] Rellenando formulario: {nombre}")
            try:
                await formulario.rellenar(page, jugador, self.log)

                if self.dry_run:
                    # Capturar screenshot de verificación
                    ss_path = SCREENSHOTS_DIR / f"dryrun_{idx}_{jugador.get('dni', 'x')}.png"
                    await page.screenshot(path=str(ss_path), full_page=True)
                    self.log(f"  📸 Screenshot guardado: {ss_path.name}")

                self.log(f"  ✔ {'[DRY-RUN] Simulado' if self.dry_run else 'Enviado'}: {nombre}")
            except Exception as exc:
                self.log(f"  ✖ Error con {nombre}: {exc}")

    # ── Flujo principal ──────────────────────────────────────────

    async def ejecutar(self) -> None:
        """Ejecuta el flujo completo de automatización."""
        self.log(f"Equipos a procesar: {self.equipo_ids}")
        if self.dry_run:
            self.log("⚙ Modo DRY-RUN activo: no se enviarán formularios.")

        async with async_playwright() as pw:
            page = await self._launch_browser(pw)
            try:
                # FASE 1 – Club: login + descarga
                await self.login_club(page)
                rutas_csv = await self.descargar_csvs(page)
                if not rutas_csv:
                    self.log("⚠ No se descargó ningún CSV. Abortando.")
                    return

                # FASE 2 – Procesado de CSVs
                jugadores = self.procesar_csvs(rutas_csv)
                if not jugadores:
                    self.log("⚠ No hay jugadores para inscribir. Abortando.")
                    return
                self.log(f"Total jugadores a inscribir: {len(jugadores)}")

                # FASE 3 – Federación: login + formularios
                fed_page = await self._context.new_page()
                await self.login_federacion(fed_page)
                await self.inscribir_jugadores(fed_page, jugadores)

                self.log("═══ Automatización finalizada ═══")
            except Exception as exc:
                self.log(f"✖ Error fatal: {exc}")
            finally:
                await self._close_browser()


# ══════════════════════════════════════════════════════════════════
#  Función de conveniencia (para llamar desde la GUI)
# ══════════════════════════════════════════════════════════════════

async def ejecutar_automatizacion(
    *,
    headless: bool = True,
    dry_run: bool = False,
    pause_before_submit: bool = False,
    equipo_ids: Optional[List[int]] = None,
    log: Optional[LogCallback] = None,
) -> None:
    """Wrapper que crea un AutomationHandler y ejecuta el flujo."""
    handler = AutomationHandler(
        headless=headless,
        dry_run=dry_run,
        pause_before_submit=pause_before_submit,
        equipo_ids=equipo_ids,
        log=log,
    )
    await handler.ejecutar()


async def descargar_todos_csvs(
    *,
    headless: bool = True,
    dry_run: bool = False,
    equipo_ids: Optional[List[int]] = None,
    log: Optional[LogCallback] = None,
) -> List[Path]:
    """Inicia sesión, busca los IDs de equipos (si no se proveen) y descarga los CSV correspondientes."""
    handler = AutomationHandler(
        headless=headless,
        dry_run=dry_run,
        pause_before_submit=False,
        equipo_ids=None,  # Siempre scrapeamos la lista completa
        log=log,
    )
    
    handler.log("Iniciando descarga de TODOS los CSVs...")
    if handler.dry_run:
        handler.log("⚙ Modo DRY-RUN activo: simulando descarga.")
        
    rutas_descargadas: List[Path] = []
    
    async with async_playwright() as pw:
        page = await handler._launch_browser(pw)
        try:
            # Login
            await handler.login_club(page)
            
            # Si se pasaron IDs explícitos, los usamos. Si no, scrapear siempre.
            if equipo_ids:
                handler.equipo_ids = equipo_ids
                handler.equipo_nombres = {eid: f"Equipo_{eid}" for eid in equipo_ids}
                handler.log(f"Usando IDs explícitos: {equipo_ids}")
            else:
                mapeo = await handler.scrape_equipos(page)
                if not mapeo:
                    handler.log("⚠ No se pudieron extraer IDs ni nombres de equipos. Abortando.")
                    return []
                handler.equipo_nombres = mapeo
                handler.equipo_ids = sorted(mapeo.keys())
            
            # Limpiar descargas antiguas si no estamos en dry_run
            if not handler.dry_run:
                try:
                    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
                    for f in DOWNLOADS_DIR.iterdir():
                        if f.suffix in (".csv", ".xlsx", ".xls"):
                            try:
                                f.unlink()
                            except Exception as e:
                                handler.log(f"⚠ No se pudo borrar el archivo antiguo {f.name}: {e}")
                except Exception as e:
                    handler.log(f"⚠ Error preparando carpeta de descargas: {e}")

            # Descarga (si dry_run es True, saltamos la descarga real o simplemente la limitamos)
            if not handler.dry_run:
                rutas_descargadas = await handler.descargar_csvs(page)
                handler.log(f"Descarga completada: {len(rutas_descargadas)} archivos en {DOWNLOADS_DIR.name}/")
            else:
                handler.log(f"DRY-RUN: Se descargarían {len(handler.equipo_ids)} CSVs.")
                
            return rutas_descargadas
        except Exception as exc:
            handler.log(f"✖ Error fatal durante la descarga: {exc}")
            return []
        finally:
            await handler._close_browser()
