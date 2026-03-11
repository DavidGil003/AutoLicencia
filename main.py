"""
main.py – Interfaz gráfica con Flet para la automatización de licencias.

Tema oscuro (#000000) con acentos naranja (#FE6800).
"""

from __future__ import annotations

import os
import subprocess
from datetime import datetime
import csv
from pathlib import Path

import flet as ft

from src.web_automation import ejecutar_automatizacion, descargar_todos_csvs, DOWNLOADS_DIR

# ── Paleta de colores ─────────────────────────────────────────────
_ACCENT = "#FE6800"
_BG_DARK = "#000000"
_BG_CARD = "#1A1A1A"
_TEXT = "#FFFFFF"
_TEXT_DIM = "#AAAAAA"
_LOG_BG = "#111111"


async def main(page: ft.Page) -> None:
    page.title = "AutoLicencia – Automatización de licencias FFCV"
    page.window.width = 860
    page.window.height = 860
    page.padding = 0
    page.bgcolor = _BG_DARK
    page.theme_mode = ft.ThemeMode.DARK
    page.scroll = ft.ScrollMode.AUTO
    page.theme = ft.Theme(
        color_scheme_seed=_ACCENT,
    )

    # ── Estado ────────────────────────────────────────────────────
    corriendo = False

    # ── Área de logs ──────────────────────────────────────────────
    log_list = ft.ListView(expand=True, spacing=2, auto_scroll=True)

    def agregar_log(mensaje: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        log_list.controls.append(
            ft.Text(
                f"[{ts}] {mensaje}",
                size=13,
                selectable=True,
                color=_TEXT,
            )
        )
        page.update()

    # ── Controles / Switches ──────────────────────────────────────
    headless_switch = ft.Switch(
        label="Modo headless",
        value=True,
        active_color=_ACCENT,
    )
    dryrun_switch = ft.Switch(
        label="Dry-run (sin enviar)",
        value=False,
        active_color=_ACCENT,
    )
    pause_switch = ft.Switch(
        label="Pausar antes de submit",
        value=False,
        active_color=_ACCENT,
    )

    progress_bar = ft.ProgressBar(visible=False, color=_ACCENT)

    # ── Acciones ──────────────────────────────────────────────────
    async def iniciar_click(e: ft.ControlEvent) -> None:
        nonlocal corriendo
        if corriendo:
            agregar_log("⚠ Ya hay una automatización en curso.")
            return

        corriendo = True
        btn_iniciar.disabled = True
        progress_bar.visible = True
        page.update()

        agregar_log("═══ Iniciando automatización ═══")
        try:
            await ejecutar_automatizacion(
                headless=headless_switch.value,
                dry_run=dryrun_switch.value,
                pause_before_submit=pause_switch.value,
                log=agregar_log,
            )
        except Exception as exc:
            agregar_log(f"✖ Error fatal: {exc}")
        finally:
            corriendo = False
            btn_iniciar.disabled = False
            progress_bar.visible = False
            page.update()

    btn_iniciar = ft.ElevatedButton(
        "Iniciar automatización",
        icon=ft.Icons.PLAY_ARROW,
        on_click=iniciar_click,
        style=ft.ButtonStyle(bgcolor=_ACCENT, color=_TEXT),
        height=48,
        width=280,
    )

    def limpiar_logs(e: ft.ControlEvent) -> None:
        log_list.controls.clear()
        page.update()

    btn_limpiar = ft.OutlinedButton(
        "Limpiar logs",
        icon=ft.Icons.DELETE_OUTLINE,
        on_click=limpiar_logs,
        style=ft.ButtonStyle(color=_ACCENT),
    )

    def copiar_logs(e: ft.ControlEvent) -> None:
        """Copia todos los mensajes del log al portapapeles usando PowerShell."""
        texto = "\n".join([str(ctrl.value) for ctrl in log_list.controls])
        try:
            proc = subprocess.Popen(
                ["powershell", "-Command", "-"],
                stdin=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            ps_cmd = "Set-Clipboard -Value " + repr(texto)
            proc.communicate(ps_cmd.encode("utf-8"))
            agregar_log("✅ Logs copiados al portapapeles.")
        except Exception as exc:
            agregar_log(f"⚠ No se pudo copiar: {exc}")

    btn_copiar = ft.OutlinedButton(
        "Copiar logs",
        icon=ft.Icons.COPY,
        on_click=copiar_logs,
        style=ft.ButtonStyle(color=_ACCENT),
    )

    # ── Sección de CSVs Descargados y Vista Previa ───────────────
    csv_radio_group = ft.RadioGroup(content=ft.ListView(expand=True, spacing=5, auto_scroll=True))
    preview_list_view = ft.ListView(expand=True, spacing=5, auto_scroll=True)
    csv_checkboxes = {}
    jugador_checkboxes = []

    def on_check_all_change(e: ft.ControlEvent) -> None:
        marcar = e.control.value
        for chk in jugador_checkboxes:
            chk.value = marcar
        page.update()

    check_all = ft.Checkbox(label="Seleccionar todos", value=False, fill_color=_ACCENT, on_change=on_check_all_change)

    def mostrar_vista_previa(archivo_nombre: str) -> None:
        preview_list_view.controls.clear()
        jugador_checkboxes.clear()
        check_all.value = False
        
        ruta = DOWNLOADS_DIR / archivo_nombre
        if not ruta.exists() or ruta.suffix.lower() != ".csv":
            preview_list_view.controls.append(ft.Text("Archivo no encontrado o no es CSV.", color=_TEXT_DIM, italic=True))
            page.update()
            return

        try:
            with open(ruta, newline='', encoding='utf-8', errors='replace') as f:
                reader = csv.DictReader(f, delimiter=';')
                jugadores = list(reader)

            if not jugadores:
                preview_list_view.controls.append(ft.Text("El archivo está vacío o sin formato.", color=_TEXT_DIM, italic=True))
            else:
                check_all.value = False
                for j in jugadores:
                    nombre = j.get("Nombre", "")
                    apellidos = j.get("Apellidos", "")
                    nombre_completo = f"{nombre} {apellidos}".strip() or "Desconocido"

                    posicion = j.get("Posición", "Sin asignar")
                    estado = j.get("Estado", "Sin estado")

                    color_estado = "#66BB6A" if "Confirmado" in estado else "#FFA726"
                    
                    chk_jugador = ft.Checkbox(value=False, fill_color=_ACCENT, data=j)
                    jugador_checkboxes.append(chk_jugador)

                    preview_list_view.controls.append(
                        ft.Container(
                            padding=8,
                            border_radius=5,
                            bgcolor="#222222",
                            content=ft.Row(
                                controls=[
                                    ft.Row(
                                        controls=[
                                            chk_jugador,
                                            ft.Column([
                                                ft.Text(nombre_completo, weight=ft.FontWeight.BOLD, size=14, color=_TEXT),
                                                ft.Text(f"Posición: {posicion}", size=12, color=_TEXT_DIM),
                                            ], expand=True, spacing=2),
                                        ],
                                        expand=True,
                                        spacing=10
                                    ),
                                    ft.Container(
                                        padding=ft.padding.symmetric(horizontal=8, vertical=4),
                                        border_radius=12,
                                        bgcolor="#333333",
                                        content=ft.Text(estado, size=11, color=color_estado, weight=ft.FontWeight.W_600)
                                    )
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            )
                        )
                    )
        except Exception as e:
            preview_list_view.controls.append(ft.Text(f"Error al leer: {e}", color="#EF5350"))
        page.update()

    def on_csv_change(e: ft.ControlEvent) -> None:
        if csv_radio_group.value:
            mostrar_vista_previa(csv_radio_group.value)
        else:
            preview_list_view.controls.clear()
            jugador_checkboxes.clear()
            check_all.value = False
            page.update()

    csv_radio_group.on_change = on_csv_change

    def actualizar_lista_csvs() -> None:
        csv_radio_group.content.controls.clear()
        csv_checkboxes.clear()
        downloads_dir = DOWNLOADS_DIR
        downloads_dir.mkdir(parents=True, exist_ok=True)
        if downloads_dir.exists() and downloads_dir.is_dir():
            archivos = [f for f in sorted(downloads_dir.iterdir()) if f.suffix in (".csv", ".xlsx", ".xls")]
            if archivos:
                for archivo in sorted(archivos):
                    rb = ft.Radio(value=archivo.name, label=archivo.name, fill_color=_ACCENT)
                    csv_checkboxes[archivo.name] = rb
                    csv_radio_group.content.controls.append(rb)
            else:
                csv_radio_group.content.controls.append(ft.Text("No hay CSVs descargados.", color=_TEXT_DIM, italic=True))
        else:
            csv_radio_group.content.controls.append(ft.Text("Carpeta downloads/ no existe ni se pudo crear.", color=_TEXT_DIM, italic=True))
        page.update()

    async def btn_descargar_click(e: ft.ControlEvent) -> None:
        nonlocal corriendo
        if corriendo:
            agregar_log("⚠ Ya hay una automatización en curso.")
            return

        corriendo = True
        btn_iniciar.disabled = True
        btn_descargar.disabled = True
        progress_bar.visible = True
        page.update()

        agregar_log("═══ Iniciando descarga de todos los CSVs ═══")
        try:
            await descargar_todos_csvs(
                headless=headless_switch.value,
                dry_run=dryrun_switch.value,
                log=agregar_log,
            )
        except Exception as exc:
            agregar_log(f"✖ Error fatal en descarga: {exc}")
        finally:
            corriendo = False
            btn_iniciar.disabled = False
            btn_descargar.disabled = False
            progress_bar.visible = False
            actualizar_lista_csvs()
            page.update()

    btn_descargar = ft.ElevatedButton(
        "Descargar Todos los CSVs",
        icon=ft.Icons.DOWNLOAD,
        on_click=btn_descargar_click,
        style=ft.ButtonStyle(bgcolor=_BG_CARD, color=_ACCENT, side=ft.border.BorderSide(1, _ACCENT)),
        height=48,
        width=280,
    )

    def preparar_subida_click(e: ft.ControlEvent) -> None:
        seleccionados = [chk.data for chk in jugador_checkboxes if chk.value]
        if not seleccionados:
            agregar_log("⚠ No se ha seleccionado ningún jugador.")
            return
        
        agregar_log(f"✅ Preparados para subida {len(seleccionados)} jugadores.")
        # Futura implementación: pasar `seleccionados` a la lógica de subida a FFCV.

    btn_preparar = ft.ElevatedButton(
        "Seleccionar y Preparar para Subida",
        icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
        on_click=preparar_subida_click,
        style=ft.ButtonStyle(bgcolor=_ACCENT, color=_TEXT),
        height=40,
    )

    # Llenar la lista al iniciar
    actualizar_lista_csvs()

    # ── Layout ────────────────────────────────────────────────────
    page.add(
        ft.Container(
            expand=True,
            padding=30,
            bgcolor=_BG_DARK,
            content=ft.Column(
                expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    # ── Header con logo ───────────────────────────
                    ft.Row(
                        controls=[
                            ft.Image(
                                src="escudo.png",
                                width=80,
                                height=80,
                                fit="contain",
                                error_content=ft.Icon(
                                    ft.Icons.SPORTS_SOCCER,
                                    size=60,
                                    color=_ACCENT,
                                ),
                            ),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        "AutoLicencia",
                                        size=30,
                                        weight=ft.FontWeight.BOLD,
                                        color=_ACCENT,
                                    ),
                                    ft.Text(
                                        "Automatiza la descarga de CSVs del club "
                                        "y la preinscripción de licencias en la FFCV.",
                                        size=13,
                                        color=_TEXT_DIM,
                                    ),
                                ],
                                spacing=2,
                            ),
                        ],
                        spacing=18,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Divider(color=_ACCENT, thickness=1),

                    # ── Opciones ──────────────────────────────────
                    ft.Container(
                        bgcolor=_BG_CARD,
                        border_radius=10,
                        padding=16,
                        content=ft.Column(
                            controls=[
                                ft.Text("Opciones", weight=ft.FontWeight.W_600, color=_TEXT),
                                ft.Row(
                                    controls=[headless_switch, dryrun_switch, pause_switch],
                                    spacing=24,
                                    wrap=True,
                                ),
                                ft.Row(
                                    controls=[btn_descargar, btn_iniciar],
                                    alignment=ft.MainAxisAlignment.START,
                                    spacing=16,
                                    wrap=True,
                                ),
                            ],
                            spacing=12,
                        ),
                    ),
                    progress_bar,

                    # ── Listas y Vista Previa (50 / 50) ────────────────────
                    ft.Row(
                        expand=True,
                        controls=[
                            # Panel Izquierdo: Archivos CSV
                            ft.Container(
                                expand=1,
                                bgcolor=_BG_CARD,
                                border_radius=10,
                                padding=16,
                                height=500,
                                content=ft.Column(
                                    controls=[
                                        ft.Text("Archivos CSV Descargados", weight=ft.FontWeight.W_600, color=_TEXT),
                                        ft.Container(
                                            content=csv_radio_group,
                                            border=ft.border.all(1, "#333333"),
                                            border_radius=8,
                                            padding=10,
                                            bgcolor=_LOG_BG,
                                            expand=True,
                                        ),
                                    ],
                                    spacing=12,
                                )
                            ),
                            # Panel Derecho: Vista Previa
                            ft.Container(
                                expand=1,
                                bgcolor=_BG_CARD,
                                border_radius=10,
                                padding=16,
                                height=500,
                                content=ft.Column(
                                    controls=[
                                        ft.Row(
                                            controls=[
                                                ft.Text("Vista Previa Jugadores CSV", weight=ft.FontWeight.W_600, color=_TEXT),
                                                check_all
                                            ],
                                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                                        ),
                                        ft.Container(
                                            content=preview_list_view,
                                            border=ft.border.all(1, "#333333"),
                                            border_radius=8,
                                            padding=10,
                                            bgcolor=_LOG_BG,
                                            expand=True,
                                        ),
                                        ft.Row(
                                            controls=[btn_preparar],
                                            alignment=ft.MainAxisAlignment.END,
                                            wrap=True,
                                        )
                                    ],
                                    spacing=12,
                                )
                            )
                        ],
                        spacing=20,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),

                    # ── Logs ──────────────────────────────────────
                    ft.Text("Registro de actividad", weight=ft.FontWeight.W_600, color=_TEXT),
                    ft.Container(
                        content=log_list,
                        expand=True,
                        border=ft.border.all(1, "#333333"),
                        border_radius=8,
                        padding=10,
                        bgcolor=_LOG_BG,
                    ),
                    ft.Row(
                        controls=[btn_copiar, btn_limpiar],
                        alignment=ft.MainAxisAlignment.END,
                    ),
                ],
            ),
        )
    )


ft.app(target=main)
