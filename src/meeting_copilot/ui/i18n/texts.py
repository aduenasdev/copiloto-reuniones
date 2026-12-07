"""Todos los textos visibles del panel, en una dataclass tipada (ADR 0008).

Cada idioma es un módulo de este paquete con una constante `TEXTS = Texts(...)` que da todos los
campos: si falta uno, pyright falla. Los parámetros van entre llaves con nombre (`{seconds}`) y
deben ser los mismos en todos los idiomas; lo comprueba una prueba.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Texts:
    # Idioma y programa
    language_name: str
    """El nombre del idioma en ese idioma: «English», «Español»."""
    app_name: str
    me: str
    others: str
    date_format: str
    """Patrón de fecha de `QLocale`, por ejemplo «d MMM yyyy»."""
    decimal_point: str
    """Separador decimal de los segundos de «transcribiendo», por ejemplo «,»."""

    # Vista en vivo
    start: str
    stop: str
    save: str
    settings: str
    meetings: str
    listening: str
    stopped: str
    title_label: str
    title_placeholder: str
    default_title: str
    transcribing: str
    new_phrases: str
    phrases_one: str
    phrases_other: str
    unsaved: str
    saved: str
    dismiss: str
    empty_hint: str
    level_me: str
    level_others: str

    # Resumen al parar (spec `resumen`)
    summary_title: str
    transcript_heading: str
    """Título del apartado de las frases en el Markdown, cuando hay resumen."""
    summary_working: str
    summary_part: str
    summary_joining: str
    summary_done: str
    summary_cancelled: str
    summary_cancel: str
    summary_collapse: str
    summary_expand: str

    # Pregunta al parar, empezar otra o salir
    ask_save_title: str
    ask_save_body: str
    save_button: str
    discard_button: str
    cancel_button: str

    # Configuración
    settings_title: str
    section_audio: str
    section_engines: str
    section_saving: str
    section_panel: str
    microphone_label: str
    output_label: str
    refresh_devices: str
    detector_label: str
    recognizer_label: str
    generator_label: str
    generator_none: str
    engine_ready: str
    engine_missing: str
    folder_label: str
    choose_folder: str
    choose_folder_title: str
    theme_label: str
    theme_system: str
    theme_dark: str
    theme_light: str
    language_label: str
    language_system: str
    always_on_top: str
    device_default: str
    device_not_found: str
    device_none: str
    locked_while_listening: str

    # Reuniones
    meetings_title: str
    col_date: str
    col_title: str
    col_duration: str
    col_phrases: str
    unreadable: str
    open_folder: str
    open_in_editor: str
    delete: str
    close: str
    delete_title: str
    delete_body: str
    no_meetings: str

    # Bandeja del sistema y notificaciones (nunca con texto ni título de la reunión)
    tray_show: str
    tray_meetings: str
    tray_settings: str
    tray_open_folder: str
    tray_quit: str
    tooltip_listening: str
    tooltip_stopped: str
    notify_hidden: str
    notify_started: str
    notify_stopped: str
    notify_saved: str
    notify_warning: str
    notify_error: str
    notify_summary_done: str
    notify_summary_failed: str

    # Avisos del dominio (`NoticeCode`) y de la interfaz
    notice_source_silent: str
    notice_component_failed: str
    component_audio_source: str
    component_detector: str
    component_recognizer: str
    notice_microphone_missing: str
    notice_output_missing: str
    notice_no_microphone: str
    notice_no_output: str
    notice_microphone_failed: str
    notice_output_failed: str
    notice_audio_unavailable: str
    notice_engine_missing: str
    engine_detector: str
    engine_recognizer: str
    engine_generator: str
    notice_model_missing: str
    notice_server_missing: str
    notice_model_remote: str
    notice_summary_failed: str
    notice_settings_unreadable: str
    notice_settings_save_failed: str
    notice_save_failed: str
    notice_load_failed: str
    notice_delete_failed: str


def plural(n: int, one: str, other: str) -> str:
    """El texto en singular o en plural, con `{n}` ya puesto. Basta para inglés y español."""
    return (one if n == 1 else other).format(n=n)
