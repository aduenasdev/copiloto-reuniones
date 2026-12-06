"""Raíz de composición: elección por nombre y error con un nombre desconocido."""

from __future__ import annotations

import pytest
from tests.synth import silence, tone

from meeting_copilot.adapters.audio.fake import FakeAudioDevices, FakeAudioSource
from meeting_copilot.adapters.audio.wasapi import WasapiDevices
from meeting_copilot.adapters.llm.fake import FakeTextGenerator
from meeting_copilot.bootstrap import (
    EngineChoice,
    build_audio_devices,
    build_live_session,
    build_text_generator,
)
from meeting_copilot.core.model import AudioLevel, Speaker, Utterance


class Quiet:
    def on_utterance(self, utterance: Utterance) -> None:
        pass

    def on_level(self, level: AudioLevel) -> None:
        pass

    def on_error(self, message: str) -> None:  # pragma: no cover - no hay errores aquí
        pass

    def on_warning(self, message: str) -> None:  # pragma: no cover - no hay avisos aquí
        pass


def test_bootstrap_sesion_con_motores_falsos() -> None:
    source = FakeAudioSource(Speaker.YO, [tone(0.5), silence(0.2)])
    session = build_live_session([source], Quiet(), EngineChoice(vad="fake", asr="fake"))
    session.start()
    session.stop()
    assert [u.text for u in session.transcript.utterances] == ["voz de 0.5 s"]


def test_bootstrap_por_defecto() -> None:
    assert build_live_session([], Quiet()) is not None
    assert isinstance(build_text_generator(), FakeTextGenerator)


@pytest.mark.parametrize(
    ("choice", "kind"),
    [
        (EngineChoice(asr="parakeet-v9"), "motor de voz"),
        (EngineChoice(vad="no-existe"), "detector de voz"),
    ],
)
def test_bootstrap_nombre_desconocido(choice: EngineChoice, kind: str) -> None:
    with pytest.raises(ValueError, match=f"{kind}.*Disponibles: fake"):
        build_live_session([], Quiet(), choice)


def test_bootstrap_modelo_de_texto_desconocido() -> None:
    with pytest.raises(ValueError, match="«gpt-nube»"):
        build_text_generator(EngineChoice(llm="gpt-nube"))


def test_bootstrap_dispositivos_de_audio() -> None:
    assert isinstance(build_audio_devices(), FakeAudioDevices)
    assert isinstance(build_audio_devices(EngineChoice(audio="wasapi")), WasapiDevices)
    with pytest.raises(ValueError, match=r"sistema de audio.*fake, wasapi"):
        build_audio_devices(EngineChoice(audio="alsa"))
