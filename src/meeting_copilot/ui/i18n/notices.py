"""De `Notice` (código y parámetros, sin texto) al texto del idioma activo (ADR 0008)."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from meeting_copilot.core.model import (
    Component,
    DeviceKind,
    EngineKind,
    Notice,
    NoticeCode,
    Speaker,
)
from meeting_copilot.ui.i18n.texts import Texts


def speaker_label(t: Texts, speaker: Speaker) -> str:
    return t.me if speaker is Speaker.YO else t.others


def _speaker(t: Texts, p: Mapping[str, str]) -> str:
    try:
        return speaker_label(t, Speaker(p.get("speaker", "")))
    except ValueError:
        return p.get("speaker", "")


def _component(t: Texts, p: Mapping[str, str]) -> str:
    names = {
        Component.AUDIO_SOURCE.value: t.component_audio_source,
        Component.DETECTOR.value: t.component_detector,
        Component.RECOGNIZER.value: t.component_recognizer,
    }
    return names.get(p.get("component", ""), p.get("component", ""))


def _engine(t: Texts, p: Mapping[str, str]) -> str:
    names = {
        EngineKind.DETECTOR.value: t.engine_detector,
        EngineKind.RECOGNIZER.value: t.engine_recognizer,
        EngineKind.GENERATOR.value: t.engine_generator,
    }
    return names.get(p.get("engine", ""), p.get("engine", ""))


def _is_microphone(p: Mapping[str, str]) -> bool:
    return p.get("kind") == DeviceKind.MICROFONO.value


def _missing(t: Texts, p: Mapping[str, str]) -> str:
    name = p.get("name", "")
    if not name:
        return t.notice_no_microphone if _is_microphone(p) else t.notice_no_output
    text = t.notice_microphone_missing if _is_microphone(p) else t.notice_output_missing
    return text.format(name=name)


def _failed(t: Texts, p: Mapping[str, str]) -> str:
    text = t.notice_microphone_failed if _is_microphone(p) else t.notice_output_failed
    return text.format(name=p.get("name", ""), error=p.get("error", ""))


RENDERERS: Mapping[NoticeCode, Callable[[Texts, Mapping[str, str]], str]] = {
    NoticeCode.SOURCE_SILENT: lambda t, p: t.notice_source_silent.format(speaker=_speaker(t, p)),
    NoticeCode.COMPONENT_FAILED: lambda t, p: t.notice_component_failed.format(
        component=_component(t, p), error=p.get("error", "")
    ),
    NoticeCode.DEVICE_MISSING: _missing,
    NoticeCode.DEVICE_FAILED: _failed,
    NoticeCode.AUDIO_UNAVAILABLE: lambda t, _: t.notice_audio_unavailable,
    NoticeCode.ENGINE_MISSING: lambda t, p: t.notice_engine_missing.format(
        engine=_engine(t, p), name=p.get("name", "")
    ),
    NoticeCode.MODEL_MISSING: lambda t, p: t.notice_model_missing.format(
        name=p.get("name", ""), command=p.get("command", "")
    ),
    NoticeCode.SERVER_MISSING: lambda t, p: t.notice_server_missing.format(name=p.get("name", "")),
    NoticeCode.MODEL_REMOTE: lambda t, p: t.notice_model_remote.format(name=p.get("name", "")),
    NoticeCode.SUMMARY_FAILED: lambda t, p: t.notice_summary_failed.format(
        error=p.get("error", "")
    ),
}
"""Un texto por código. Una prueba recorre `NoticeCode` para que ninguno se quede sin texto."""


def render(t: Texts, notice: Notice) -> str:
    """El texto del aviso en el idioma de `t`."""
    return RENDERERS[notice.code](t, notice.params)
