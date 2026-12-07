"""Preparar una reunión (spec `configuracion`): opciones, valores por defecto y validación."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from tests.listeners import Recorder
from tests.synth import silence, tone

from meeting_copilot.adapters.asr.fake import FakeSpeechRecognizer
from meeting_copilot.adapters.audio.fake import FakeAudioDevices, FakeAudioSource
from meeting_copilot.adapters.llm.fake import FakeTextGenerator
from meeting_copilot.adapters.vad.fake import FakeVoiceActivityDetector
from meeting_copilot.app.session_setup import SessionSetup
from meeting_copilot.bootstrap import RegistryCatalog, build_session_setup
from meeting_copilot.core.errors import AudioDeviceError, EngineUnavailableError, SetupError
from meeting_copilot.core.model import (
    NO_GENERATOR,
    AudioDevice,
    DeviceKind,
    EngineKind,
    Notice,
    NoticeCode,
    Settings,
)
from meeting_copilot.core.ports import SpeechRecognizer

MIC = AudioDevice("Micrófono USB", DeviceKind.MICROFONO)
MIC_DEFAULT = AudioDevice("Micrófono Realtek", DeviceKind.MICROFONO, is_default=True)
SPEAKERS = AudioDevice("Altavoces", DeviceKind.SALIDA, is_default=True)
FOLDER = Path("C:/Reuniones")
MISSING_MODEL = Notice(NoticeCode.MODEL_MISSING, {"name": "parakeet-v3", "command": "just modelos"})


def devices() -> FakeAudioDevices:
    return FakeAudioDevices(
        {MIC: [tone(0.3), silence(0.2)], MIC_DEFAULT: [], SPEAKERS: [tone(0.4), silence(0.2)]}
    )


def unavailable() -> SpeechRecognizer:
    raise EngineUnavailableError("Falta el modelo.", MISSING_MODEL)


def catalog(**availability: Notice | None) -> RegistryCatalog:
    return RegistryCatalog(
        detectors={"fake": FakeVoiceActivityDetector},
        recognizers={"fake": FakeSpeechRecognizer, "parakeet-v3": unavailable},
        generators={},
        availability={name: (lambda n=n: n) for name, n in availability.items()},
    )


def setup(**availability: Notice | None) -> SessionSetup:
    return SessionSetup(devices(), catalog(**availability), FOLDER)


def test_setup_primera_vez() -> None:
    defaults = setup(**{"parakeet-v3": MISSING_MODEL}).defaults()
    assert defaults == Settings(
        microphone="Micrófono Realtek",
        output="Altavoces",
        detector="fake",
        recognizer="fake",  # el primero disponible: parakeet-v3 no lo está
        folder=FOLDER,
    )
    assert defaults.theme.value == "system"
    assert defaults.language == "system"
    assert defaults.always_on_top


def test_setup_reales_delante_y_falsos_al_final() -> None:
    options = setup().options()
    assert [e.name for e in options.recognizers] == ["parakeet-v3", "fake"]
    assert [e.label for e in options.recognizers] == ["Parakeet v3", "Fake"]
    assert options.generators == ()
    assert [d.name for d in options.microphones] == ["Micrófono USB", "Micrófono Realtek"]
    assert setup().defaults().recognizer == "parakeet-v3"


def test_setup_motor_no_disponible_dice_por_que() -> None:
    options = setup(**{"parakeet-v3": MISSING_MODEL}).options()
    parakeet = options.recognizers[0]
    assert not parakeet.available
    assert parakeet.reason == MISSING_MODEL


def test_setup_sin_nada_que_elegir() -> None:
    empty = SessionSetup(FakeAudioDevices({}), RegistryCatalog({}, {}, {}, {}), FOLDER)
    defaults = empty.defaults()
    assert (defaults.microphone, defaults.output, defaults.detector) == ("", "", "")


def test_setup_microfono_desconectado() -> None:
    chosen = replace(setup().defaults(), microphone="Micrófono de ayer")
    problems = setup().problems(chosen)
    assert problems == [
        Notice(NoticeCode.DEVICE_MISSING, {"kind": "micrófono", "name": "Micrófono de ayer"})
    ]
    with pytest.raises(SetupError) as raised:
        setup().build(chosen, Recorder())
    assert raised.value.notices == tuple(problems)


def test_setup_motor_no_disponible_no_empieza() -> None:
    chosen = replace(setup().defaults(), recognizer="parakeet-v3")
    s = setup(**{"parakeet-v3": MISSING_MODEL})
    assert s.problems(chosen) == [MISSING_MODEL]
    with pytest.raises(SetupError):
        s.build(chosen, Recorder())


def test_setup_motor_que_no_existe() -> None:
    chosen = replace(setup().defaults(), detector="silero")
    assert setup().problems(chosen) == [
        Notice(NoticeCode.ENGINE_MISSING, {"engine": "detector", "name": "silero"})
    ]


def test_setup_motor_que_falla_al_cargar() -> None:
    """Disponible según la comprobación ligera, pero falla al construirlo: no empieza."""
    chosen = replace(setup().defaults(), recognizer="parakeet-v3")
    with pytest.raises(SetupError) as raised:
        setup().build(chosen, Recorder())
    assert raised.value.notices == (MISSING_MODEL,)


def test_setup_dispositivo_que_desaparece_al_abrir() -> None:
    class Vanishing(FakeAudioDevices):
        def open(self, device: AudioDevice) -> FakeAudioSource:
            raise AudioDeviceError("Se fue.", Notice(NoticeCode.DEVICE_FAILED))

    s = SessionSetup(Vanishing({MIC: [], SPEAKERS: []}), catalog(), FOLDER)
    with pytest.raises(SetupError) as raised:
        s.build(replace(s.defaults(), microphone=MIC.name), Recorder())
    assert raised.value.notices[0].code is NoticeCode.DEVICE_FAILED


def test_setup_sin_audio_no_rompe_las_opciones() -> None:
    class NoAudio(FakeAudioDevices):
        def devices(self) -> list[AudioDevice]:
            raise AudioDeviceError("Sin WASAPI.", Notice(NoticeCode.AUDIO_UNAVAILABLE))

    s = SessionSetup(NoAudio(), catalog(), FOLDER)
    assert s.options().microphones == ()
    assert s.devices is not None


def test_setup_construye_y_transcribe_las_dos_fuentes() -> None:
    s = setup()
    recorder = Recorder()
    session = s.build(replace(s.defaults(), microphone=MIC.name, recognizer="fake"), recorder)
    session.start()
    session.stop()
    assert sorted(u.text for u in session.transcript.utterances) == [
        "voz de 0.3 s",
        "voz de 0.4 s",
    ]


def test_setup_catalogo_motor_desconocido() -> None:
    with pytest.raises(EngineUnavailableError) as raised:
        catalog().detector("silero")
    assert raised.value.notice.code is NoticeCode.ENGINE_MISSING
    assert catalog().engines(EngineKind.DETECTOR)[0].available


def test_setup_desde_bootstrap(tmp_path: Path) -> None:
    s = build_session_setup(folder=tmp_path)
    assert s.defaults().folder == tmp_path
    assert build_session_setup().defaults().folder.name == "Copiloto de reuniones"


# ------------------------------------------------------------------ modelo de texto (`resumen`)

OLLAMA_CLOSED = Notice(NoticeCode.SERVER_MISSING, {"name": "Ollama"})


def text_catalog(**availability: Notice | None) -> RegistryCatalog:
    return RegistryCatalog(
        detectors={"fake": FakeVoiceActivityDetector},
        recognizers={"fake": FakeSpeechRecognizer},
        generators={"fake": FakeTextGenerator, "qwen": FakeTextGenerator},
        availability={name: (lambda n=n: n) for name, n in availability.items()},
    )


def test_setup_modelo_de_texto_por_defecto_el_real() -> None:
    setup = SessionSetup(devices(), text_catalog(), FOLDER)
    assert setup.defaults().generator == "qwen"


def test_setup_sin_ollama_el_modelo_de_texto_es_ninguno_y_no_el_falso() -> None:
    setup = SessionSetup(devices(), text_catalog(qwen=OLLAMA_CLOSED), FOLDER)
    options = setup.options()
    assert [(g.name, g.fake) for g in options.generators] == [("qwen", False), ("fake", True)]
    assert setup.defaults().generator == NO_GENERATOR


def test_setup_modelo_de_texto_que_falta_no_impide_empezar() -> None:
    setup = SessionSetup(devices(), text_catalog(qwen=OLLAMA_CLOSED), FOLDER)
    settings = replace(setup.defaults(), generator="qwen")
    assert setup.problems(settings) == []
    with pytest.raises(SetupError) as error:
        setup.text_generator(settings)
    assert error.value.notices == (OLLAMA_CLOSED,)


def test_setup_modelo_de_texto_ninguno_y_disponible() -> None:
    setup = SessionSetup(devices(), text_catalog(), FOLDER)
    assert setup.text_generator(replace(setup.defaults(), generator=NO_GENERATOR)) is None
    generator = setup.text_generator(replace(setup.defaults(), generator="fake"))
    assert isinstance(generator, FakeTextGenerator)


def test_setup_modelo_de_texto_que_no_existe() -> None:
    setup = SessionSetup(devices(), text_catalog(), FOLDER)
    with pytest.raises(SetupError) as error:
        setup.text_generator(replace(setup.defaults(), generator="gpt-nube"))
    (notice,) = error.value.notices
    assert notice.code is NoticeCode.ENGINE_MISSING
    assert notice.params == {"engine": "generator", "name": "gpt-nube"}


def test_setup_modelo_de_texto_que_falla_al_crearse() -> None:
    def broken() -> FakeTextGenerator:
        raise EngineUnavailableError("No.", OLLAMA_CLOSED)

    catalog = RegistryCatalog(
        detectors={"fake": FakeVoiceActivityDetector},
        recognizers={"fake": FakeSpeechRecognizer},
        generators={"roto": broken},
        availability={},
    )
    setup = SessionSetup(devices(), catalog, FOLDER)
    with pytest.raises(SetupError) as error:
        setup.text_generator(replace(setup.defaults(), generator="roto"))
    assert error.value.notices == (OLLAMA_CLOSED,)
