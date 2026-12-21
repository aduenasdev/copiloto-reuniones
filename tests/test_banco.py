"""Banco de audio (spec `banco-de-audio`): integridad, generación, métricas y umbrales."""

from __future__ import annotations

import dataclasses
import shutil
import subprocess
import wave
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

import numpy as np
import pytest
from tests.synth import silence, tone

from meeting_copilot.adapters.vad.fake import FakeVoiceActivityDetector
from meeting_copilot.bootstrap import RECOGNIZERS
from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import (
    SAMPLE_RATE,
    AudioFrame,
    EngineInfo,
    Notice,
    NoticeCode,
    Samples,
    Speaker,
    SpeechSegment,
)
from meeting_copilot.core.ports import SpeechRecognizer
from scripts.banco import evaluar as ev
from scripts.banco import generar as gen

AUDIO = Path(__file__).parent / "audio"
CLIPS = ev.load_manifest(AUDIO)


def fake_synth(voice: str, text: str) -> Samples:
    """Tono de duración proporcional al texto; cada voz, en su frecuencia."""
    hz = 220.0 if voice == "Davefx" else 140.0
    return tone(len(text) * 0.07, hz=hz)


def missing_voice(voice: str, text: str) -> Samples:
    if voice == "Ald":
        msg = "Falta la voz Ald (Ald.onnx): `just banco-generar` la descarga."
        raise gen.VoiceMissingError(msg)
    return fake_synth(voice, text)


def evaluate_or_skip(limits: ev.Thresholds) -> ev.Report:
    """Evalúa una combinación; si un motor no puede cargarse, la salta con su motivo."""
    try:
        return ev.evaluate_by_name(limits.vad, limits.asr, AUDIO)
    except EngineUnavailableError as exc:
        pytest.skip(f"{limits.name}: {exc}")


def limits(vad: str = "fake", asr: str = "fake", wer_limpio_max: float = 0.15) -> ev.Thresholds:
    return ev.Thresholds(vad, asr, wer_limpio_max, 0.3, 0, 2.0)


class ByLoudness:
    """Motor de prueba: «hola mundo» si hay sonido y `on_silence` si el trozo es silencio."""

    def __init__(self, on_silence: str) -> None:
        self.on_silence = on_silence

    def info(self) -> EngineInfo:
        return EngineInfo("Prueba", "MIT")

    def transcribe(self, segment: SpeechSegment) -> str:
        return "Hola, mundo." if np.max(np.abs(segment.samples)) > 0 else self.on_silence


class Everything:
    """Detector de prueba: todo el audio es un solo trozo de voz, también el silencio."""

    def __init__(self) -> None:
        self._frames: list[AudioFrame] = []

    def feed(self, frame: AudioFrame) -> list[SpeechSegment]:
        self._frames.append(frame)
        return []

    def flush(self) -> list[SpeechSegment]:
        if not self._frames:
            return []
        first = self._frames[0]
        samples = np.concatenate([f.samples for f in self._frames])
        self._frames = []
        return [SpeechSegment(first.speaker, samples, first.start)]


def small_bank(tmp_path: Path, clips: Sequence[tuple[str, str, str, Samples]]) -> list[ev.Clip]:
    out: list[ev.Clip] = []
    for clip_id, tipo, referencia, samples in clips:
        gen.write_wav(tmp_path / f"{clip_id}.wav", samples)
        duration = len(samples) / SAMPLE_RATE
        out.append(ev.Clip(clip_id, f"{clip_id}.wav", tipo, (), duration, referencia, ""))
    return out


# ------------------------------------------------------------------ integridad


def test_banco_integro() -> None:
    assert ev.integrity_problems(AUDIO) == []


def test_banco_grabacion_cambiada_se_nombra(tmp_path: Path) -> None:
    shutil.copytree(AUDIO, tmp_path, dirs_exist_ok=True)
    wav = tmp_path / "limpio-davefx.wav"
    data = bytearray(wav.read_bytes())
    data[-1] ^= 0xFF
    wav.write_bytes(bytes(data))
    (tmp_path / "huerfano.wav").write_bytes(wav.read_bytes())
    problems = ev.integrity_problems(tmp_path)
    assert any("limpio-davefx" in p and "hash" in p for p in problems)
    assert any("huerfano.wav" in p for p in problems)


def test_banco_formato_y_referencias_se_comprueban(tmp_path: Path) -> None:
    clips = small_bank(tmp_path, [("a", "limpio", "", tone(0.2)), ("b", "raro", "x", tone(0.2))])
    entries = [
        gen.Entry(
            c.id, c.fichero, c.tipo, (), c.duracion, c.referencia, gen.sha256(tmp_path / c.fichero)
        )
        for c in clips
    ]
    entries.append(gen.Entry("c", "c.wav", "sin-voz", (), 1.0, "hola", "0"))
    (tmp_path / "banco.toml").write_text(gen.render_manifest(entries), encoding="utf-8")
    problems = " | ".join(ev.integrity_problems(tmp_path))
    assert "a: falta la referencia" in problems
    assert "b: tipo «raro»" in problems
    assert "c: no existe" in problems
    assert "c: una grabación sin voz no lleva referencia" in problems


def test_banco_cubre_los_casos() -> None:
    assert ev.missing_cases(CLIPS) == []


def test_banco_falta_un_caso() -> None:
    sin_largo = [c for c in CLIPS if c.id != "largo"]
    assert ev.missing_cases(sin_largo) == ["discurso de más de 15 s"]
    corto = [dataclasses.replace(c, duracion=10.0) if c.id == "largo" else c for c in CLIPS]
    assert ev.missing_cases(corto) == ["discurso de más de 15 s"]


# ------------------------------------------------------------------ generación


def test_generar_banco_con_sintesis_falsa(tmp_path: Path) -> None:
    (tmp_path / "viejo.wav").write_bytes(b"")
    entries = gen.generate(tmp_path, fake_synth)
    assert [e.id for e in entries] == [c.id for c in CLIPS]
    assert not (tmp_path / "viejo.wav").exists()
    assert ev.integrity_problems(tmp_path) == []
    assert ev.missing_cases(ev.load_manifest(tmp_path)) == []
    again = gen.generate(tmp_path, fake_synth)
    assert [e.sha256 for e in again] == [e.sha256 for e in entries]  # semilla fija


def test_generar_falta_una_voz_no_escribe_nada(tmp_path: Path) -> None:
    with pytest.raises(gen.VoiceMissingError, match="Ald"):
        gen.generate(tmp_path / "banco", missing_voice)
    assert not (tmp_path / "banco").exists()


def test_generar_composicion() -> None:
    a, b = tone(1.0), tone(1.0, hz=140)
    mixed = gen.overlap(a, b, seconds=0.25)
    assert len(mixed) == round(1.75 * SAMPLE_RATE)
    assert np.max(np.abs(mixed)) <= 0.99 + 1e-6
    assert len(gen.pad(a)) == len(a) + SAMPLE_RATE
    assert gen.rms(gen.scale_db(a, -20)) == pytest.approx(gen.rms(a) / 10, rel=1e-3)
    assert gen.rms(silence(0)) == 0.0
    noise = gen.pink_noise(2.0, rms_dbfs=-40, seed=7)
    assert gen.rms(noise) == pytest.approx(0.01, rel=1e-3)
    assert np.array_equal(noise, gen.pink_noise(2.0, rms_dbfs=-40, seed=7))
    assert len(gen.pink_noise(0, rms_dbfs=-40, seed=7)) == 0
    noisy = gen.add_noise(a, snr_db=10, seed=1)
    snr = 20 * np.log10(gen.rms(a) / gen.rms(noisy - a))
    assert snr == pytest.approx(10, abs=0.5)
    loud = np.full(10, 2.0, dtype=np.float32)
    assert np.max(gen.limit(loud)) == pytest.approx(0.99)


def fake_voices(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ficheros de voz falsos con sus hashes en el catálogo."""
    voices: dict[str, gen.Voice] = {}
    for name in ("Davefx", "Ald"):
        model = tmp_path / f"{name}.onnx"
        model.write_bytes(name.encode())
        config = tmp_path / f"{name}.onnx.json"
        config.write_bytes(b"{}")
        voices[name] = gen.Voice(name, gen.sha256(model), gen.sha256(config))
    monkeypatch.setattr(gen, "VOICES", voices)
    monkeypatch.setattr(gen, "VOICES_DIR", tmp_path)


def write_22k(path: Path, seconds: float) -> None:
    rate = 22_050
    t = np.arange(round(seconds * rate)) / rate
    pcm = (np.sin(2 * np.pi * 440 * t) * 0.3 * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm.tobytes())


def test_generar_sintesis_con_piper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_voices(tmp_path, monkeypatch)
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append((args, kwargs))
        write_22k(Path(args[args.index("-f") + 1]), 0.3)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(gen.subprocess, "run", fake_run)
    samples = gen.piper_synth("Davefx", "¿Qué tal?")
    assert len(samples) == round(0.3 * SAMPLE_RATE)  # remuestreado de 22 050 a 16 000 Hz
    args, kwargs = calls[0]
    assert args[: args.index("-m")] == ["uvx", "--from", gen.PIPER, "python"]
    assert args[args.index("-m", args.index("piper")) + 1] == str(tmp_path / "Davefx.onnx")
    assert args[args.index("--noise-scale") + 1] == "0"
    assert kwargs["input"] == "¿Qué tal?"
    env = cast("dict[str, str]", kwargs["env"])
    assert env["PYTHONUTF8"] == "1"
    assert "VIRTUAL_ENV" not in env


def test_generar_sintesis_con_piper_a_16k(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_voices(tmp_path, monkeypatch)

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        gen.write_wav(Path(args[args.index("-f") + 1]), tone(0.2))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(gen.subprocess, "run", fake_run)
    samples = gen.piper_synth("Ald", "hola")  # ya a 16 kHz: no se remuestrea
    assert np.allclose(samples, tone(0.2), atol=1 / 32768)


def test_generar_sintesis_con_piper_falla(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_voices(tmp_path, monkeypatch)

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 1, "", "Traceback\nOSError: modelo roto\n")

    monkeypatch.setattr(gen.subprocess, "run", fake_run)
    with pytest.raises(gen.VoiceMissingError, match="voz Ald: OSError: modelo roto"):
        gen.piper_synth("Ald", "hola")


def test_generar_wav_estereo_no_vale(tmp_path: Path) -> None:
    path = tmp_path / "estereo.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(b"\0" * 8)
    with pytest.raises(gen.VoiceMissingError, match="2 canales"):
        gen.read_any_wav(path)


def test_generar_voz_que_falta_o_no_coincide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_voices(tmp_path, monkeypatch)
    assert gen.voice_files("Ald", tmp_path) == tmp_path / "Ald.onnx"
    (tmp_path / "Ald.onnx.json").write_bytes(b"cambiado")
    with pytest.raises(gen.VoiceMissingError, match="no coincide con su SHA-256"):
        gen.voice_files("Ald", tmp_path)
    (tmp_path / "Ald.onnx").unlink()
    with pytest.raises(gen.VoiceMissingError, match="Falta la voz Ald"):
        gen.voice_files("Ald", tmp_path)


def test_generar_main(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(gen, "piper_synth", fake_synth)
    assert gen.main([str(tmp_path)]) == 0
    assert "9 grabaciones" in capsys.readouterr().out
    monkeypatch.setattr(gen, "piper_synth", missing_voice)
    assert gen.main([str(tmp_path / "otro")]) == 1
    assert "Falta la voz Ald" in capsys.readouterr().err


# ------------------------------------------------------------------ métricas


def test_evaluar_normalizacion() -> None:
    assert ev.normalize("¿Buenos   días, a TODOS?") == "buenos días a todos"
    assert ev.normalize("Está bien.") != ev.normalize("esta bien")


def test_evaluar_puntuacion_no_cuenta(tmp_path: Path) -> None:
    clips = small_bank(tmp_path, [("frase", "limpio", "Buenos días a todos.", gen.pad(tone(1)))])

    class Said:
        def info(self) -> EngineInfo:
            return EngineInfo("Prueba", "MIT")

        def transcribe(self, segment: SpeechSegment) -> str:
            return "buenos días, a todos"

    report = ev.evaluate(clips, tmp_path, FakeVoiceActivityDetector, Said())
    assert report.results[0].wer == 0
    assert report.wer_limpio == 0
    assert report.wer_dificil is None


@pytest.mark.parametrize(("on_silence", "invented"), [("Gracias.", 1), ("", 0)])
def test_evaluar_silencio_con_texto_inventado(
    tmp_path: Path, on_silence: str, invented: int
) -> None:
    clips = small_bank(
        tmp_path,
        [("voz", "limpio", "hola mundo", tone(1)), ("silencio", "sin-voz", "", silence(1))],
    )
    report = ev.evaluate(clips, tmp_path, Everything, ByLoudness(on_silence))
    assert report.inventadas == invented
    assert report.wer_limpio == 0  # el silencio no cambia el WER de voz limpia


def test_evaluar_latencia_y_tiempo_real(tmp_path: Path) -> None:
    clips = small_bank(tmp_path, [("voz", "limpio", "hola mundo", tone(1))])
    report = ev.evaluate(clips, tmp_path, Everything, ByLoudness(""), ("prueba", "prueba"))
    assert len(report.results[0].durations) == 1
    assert report.p50 is not None and report.p95 is not None
    assert 0 <= report.p50 <= report.p95
    assert report.rtf >= 0
    assert ev.percentile([], 95) is None
    assert ev.Report("v", "a", ()).rtf == 0.0


def test_evaluar_banco_entero_con_los_falsos() -> None:
    report = ev.evaluate_by_name("fake", "fake", AUDIO)
    assert [r.clip.id for r in report.results] == [c.id for c in CLIPS]
    text = ev.format_report(report)
    for clip in CLIPS:
        assert clip.id in text
    assert "WER de voz limpia" in text


def test_evaluar_orden(capsys: pytest.CaptureFixture[str]) -> None:
    assert ev.main(["--vad", "fake", "--asr", "fake"]) == 0
    assert "limpio-davefx" in capsys.readouterr().out
    assert ev.main(["--asr", "no-existe"]) == 2
    assert "Disponibles: fake" in capsys.readouterr().err


def unavailable() -> SpeechRecognizer:
    msg = "Falta el modelo de prueba: descárgalo con la orden de modelos."
    notice = Notice(NoticeCode.MODEL_MISSING, {"name": "prueba", "command": "just modelos"})
    raise EngineUnavailableError(msg, notice)


def test_evaluar_orden_motor_no_disponible(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    registry = cast(dict[str, Callable[[], SpeechRecognizer]], RECOGNIZERS)
    monkeypatch.setitem(registry, "sin-modelo", unavailable)
    assert ev.main(["--asr", "sin-modelo"]) == 2
    assert "Falta el modelo" in capsys.readouterr().err


# ------------------------------------------------------------------ umbrales


def test_umbral_superado() -> None:
    clip = ev.Clip("c", "c.wav", "limpio", (), 1.0, "uno dos tres cuatro cinco", "")
    hard = ev.Clip("d", "d.wav", "dificil", (), 1.0, "hola", "")
    report = ev.Report(
        "v",
        "a",
        (
            ev.ClipResult(clip, "uno dos tres cuatro seis", (0.1,)),
            ev.ClipResult(hard, "hola", (0.1,)),
        ),
    )
    assert report.wer_limpio == pytest.approx(0.2)
    assert ev.check(report, limits("v", "a", wer_limpio_max=0.15)) == [
        "v+a: WER de voz limpia 0,20 > 0,15"
    ]
    assert ev.check(report, limits("v", "a", wer_limpio_max=0.25)) == []


def test_umbral_motor_no_disponible_se_salta(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = cast(dict[str, Callable[[], SpeechRecognizer]], RECOGNIZERS)
    monkeypatch.setitem(registry, "sin-modelo", unavailable)
    with pytest.raises(pytest.skip.Exception, match="fake\\+sin-modelo: Falta el modelo"):
        evaluate_or_skip(limits(asr="sin-modelo"))


def test_umbral_nombre_mal_escrito() -> None:
    with pytest.raises(ValueError, match="parakeet-v9"):
        evaluate_or_skip(limits(asr="parakeet-v9"))


def test_umbrales_se_leen(tmp_path: Path) -> None:
    assert isinstance(ev.load_thresholds(AUDIO / ev.THRESHOLDS), list)
    path = tmp_path / "umbrales.toml"
    path.write_text(
        '[[combinacion]]\nvad = "silero"\nasr = "parakeet-v3"\nwer_limpio_max = 0.1\n'
        "wer_dificil_max = 0.3\ninventadas_max = 0\np95_max_s = 2.0\n",
        encoding="utf-8",
    )
    (entry,) = ev.load_thresholds(path)
    assert entry.name == "silero+parakeet-v3"
    assert (entry.wer_limpio_max, entry.inventadas_max, entry.p95_max_s) == (0.1, 0, 2.0)


@pytest.mark.usefixtures("real_models")
@pytest.mark.parametrize(
    "combination", ev.load_thresholds(AUDIO / ev.THRESHOLDS), ids=lambda t: t.name
)
def test_banco_umbrales(combination: ev.Thresholds) -> None:
    report = evaluate_or_skip(combination)
    assert ev.check(report, combination) == []


def test_umbral_sin_medir_falla() -> None:
    clip = ev.Clip("c", "c.wav", "limpio", (), 1.0, "hola", "")
    report = ev.Report("v", "a", (ev.ClipResult(clip, "hola", ()),))
    failures = ev.check(report, limits("v", "a"))
    assert "v+a: WER de voz difícil sin medir (no hay grabaciones o trozos)" in failures
    assert "v+a: latencia p95 (s) sin medir (no hay grabaciones o trozos)" in failures


class AlwaysFails:
    def info(self) -> EngineInfo:
        return EngineInfo("Falla", "MIT")

    def transcribe(self, segment: SpeechSegment) -> str:
        raise RuntimeError("fallo")


def test_evaluar_errores_del_motor_cuentan(tmp_path: Path) -> None:
    clips = small_bank(
        tmp_path,
        [("voz", "limpio", "hola", tone(1)), ("silencio", "sin-voz", "", silence(1))],
    )
    report = ev.evaluate(clips, tmp_path, Everything, AlwaysFails())
    assert report.errores == 2
    assert report.inventadas == 0  # sin contar errores, esto pasaría por bueno
    assert "v+a: 2 errores del detector o del motor" in ev.check(
        dataclasses.replace(report, vad="v", asr="a"), limits("v", "a", wer_limpio_max=1.0)
    )
    assert "Errores:             2" in ev.format_report(report)


def test_evaluar_orden_falla_con_errores(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    registry = cast(dict[str, Callable[[], SpeechRecognizer]], RECOGNIZERS)
    monkeypatch.setitem(registry, "roto", AlwaysFails)
    assert ev.main(["--asr", "roto"]) == 1
    assert "errores del detector o del motor" in capsys.readouterr().err


def test_evaluar_motor_se_carga_una_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    def counted() -> SpeechRecognizer:
        calls.append(1)
        return ByLoudness("")

    registry = cast(dict[str, Callable[[], SpeechRecognizer]], RECOGNIZERS)
    monkeypatch.setitem(registry, "contado", counted)
    report = ev.evaluate_by_name("fake", "contado", AUDIO)
    assert len(report.results) == len(CLIPS)
    assert calls == [1]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('[[combinaciones]]\nvad = "x"\n', "claves desconocidas"),
        ('[combinacion]\nvad = "x"\n', "lista de tablas"),
        ('[[combinacion]]\nvad = "silero"\nasr = "p"\n', "faltan"),
    ],
    ids=["clave-mal-escrita", "tabla-simple", "faltan-campos"],
)
def test_umbrales_mal_escritos_fallan(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "umbrales.toml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        ev.load_thresholds(path)


def test_banco_tipo_cambiado_cuenta_como_caso_que_falta() -> None:
    changed = [
        dataclasses.replace(c, tipo="limpio") if c.id == "voz-con-ruido" else c for c in CLIPS
    ]
    assert ev.missing_cases(changed) == ["voz con ruido"]


def test_banco_duplicados_y_referencia_vacia(tmp_path: Path) -> None:
    gen.write_wav(tmp_path / "a.wav", tone(0.2))
    digest = gen.sha256(tmp_path / "a.wav")
    entries = [
        gen.Entry("a", "a.wav", "limpio", (), 0.2, "¿?", digest),
        gen.Entry("a", "a.wav", "limpio", (), 0.2, "hola", digest),
    ]
    (tmp_path / "banco.toml").write_text(gen.render_manifest(entries), encoding="utf-8")
    problems = ev.integrity_problems(tmp_path)
    assert "a: falta la referencia" in problems
    assert "a: id repetido en el manifiesto" in problems
    assert "a.wav: fichero repetido en el manifiesto" in problems


def test_manifiesto_escapa_las_cadenas(tmp_path: Path) -> None:
    tricky = 'dijo "hola" ' + chr(92) + " y" + chr(9) + "tabuló " + chr(127) + " fin"
    entry = gen.Entry("x", "x.wav", "limpio", ("Davefx",), 1.0, tricky, "0")
    (tmp_path / "banco.toml").write_text(gen.render_manifest([entry]), encoding="utf-8")
    (clip,) = ev.load_manifest(tmp_path)
    assert clip.referencia == tricky


# ------------------------------------------------- detector (spec `deteccion-de-voz`)


def detector_limits(vad: str = "v", retraso: float = 1.0) -> ev.DetectorThresholds:
    return ev.DetectorThresholds(vad, 15.2, 0.5, retraso, 0.05)


def evaluate_detector_or_skip(limits: ev.DetectorThresholds) -> ev.Report:
    try:
        return ev.evaluate_by_name(limits.vad, "fake", AUDIO)
    except EngineUnavailableError as exc:
        pytest.skip(f"{limits.vad}: {exc}")


@pytest.mark.usefixtures("real_models")
@pytest.mark.parametrize(
    "detector", ev.load_detector_thresholds(AUDIO / ev.THRESHOLDS), ids=lambda t: t.vad
)
def test_banco_umbrales_del_detector(detector: ev.DetectorThresholds) -> None:
    report = evaluate_detector_or_skip(detector)
    assert ev.check_detector(report, detector) == []


class OneCut:
    """Detector de prueba: al recibir el audio que acaba en 2,8 s entrega voz que acaba en 2,0 s."""

    def feed(self, frame: AudioFrame) -> list[SpeechSegment]:
        if frame.end == pytest.approx(2.8):
            return [SpeechSegment(frame.speaker, tone(1.0), 1.0)]
        return []

    def flush(self) -> list[SpeechSegment]:
        return []


def test_banco_retraso_de_una_pausa() -> None:
    log = ev.DetectorLog()
    timed = ev.TimedDetector(OneCut(), log)
    for index in range(30):
        timed.feed(AudioFrame(Speaker.OTROS, silence(0.1), index / 10))
    assert timed.flush() == []
    (cut,) = log.cuts
    assert cut[1] == pytest.approx(2.0)
    clip = ev.Clip("c", "c.wav", "limpio", (), 3.0, "hola", "")
    result = ev.ClipResult(clip, "hola", (), cuts=tuple(log.cuts))
    assert result.delays == [pytest.approx(0.8)]
    assert log.seconds > 0


def test_banco_trozo_entregado_en_flush() -> None:
    log = ev.DetectorLog()
    timed = ev.TimedDetector(FakeVoiceActivityDetector(), log)
    timed.feed(AudioFrame(Speaker.OTROS, tone(1.0), 0.0))
    assert len(timed.flush()) == 1
    assert log.cuts == [(0.0, pytest.approx(1.0), pytest.approx(1.0))]


def detector_report(counts: dict[str, int], delay: float = 0.6) -> ev.Report:
    """Informe con `counts[id]` trozos de 1 s en cada grabación, entregados con `delay`."""
    results = tuple(
        ev.ClipResult(
            clip,
            "",
            (),
            cuts=tuple((0.0, 1.0, 1.0 + delay) for _ in range(counts.get(clip.id, 1))),
        )
        for clip in CLIPS
    )
    return ev.Report("v", "fake", results)


def test_detector_retraso_por_encima_del_umbral() -> None:
    report = detector_report({"pausas": 2, "silencio": 0, "ruido": 0}, delay=1.4)
    assert ev.check_detector(report, detector_limits()) == [
        "v: retraso del corte p95 (s) 1,400 > 1,000"
    ]


def test_detector_pausa_que_no_corta() -> None:
    report = detector_report({"pausas": 1, "silencio": 0, "ruido": 0})
    assert ev.check_detector(report, detector_limits()) == [
        "v: pausas dio 1 trozos y se esperaban al menos dos"
    ]


def test_detector_voz_que_no_se_oye() -> None:
    report = detector_report({"pausas": 2, "voz-baja": 0, "silencio": 0, "ruido": 0})
    assert ev.check_detector(report, detector_limits()) == ["v: voz-baja no dio ningún trozo"]


def test_detector_voz_en_grabaciones_sin_voz_y_sin_medir() -> None:
    report = detector_report({"pausas": 2})
    assert ev.check_detector(report, detector_limits()) == [
        "v: voz en grabaciones sin voz (s) 2,000 > 0,500"
    ]
    empty = ev.Report("v", "fake", (ev.ClipResult(CLIPS[0], "", (), errors=1),))
    failures = ev.check_detector(empty, detector_limits())
    assert "v: trozo más largo (s) sin medir (no hay trozos)" in failures
    assert "v: limpio-davefx no dio ningún trozo" in failures
    assert "v: 1 errores del detector o del motor" in failures


def test_detector_sin_modelo_se_salta() -> None:
    with pytest.raises(pytest.skip.Exception, match="silero: Silero VAD: no está descargado"):
        evaluate_detector_or_skip(detector_limits("silero"))


def test_detector_nombre_mal_escrito() -> None:
    with pytest.raises(ValueError, match="no-existe"):
        evaluate_detector_or_skip(detector_limits("no-existe"))


def test_detector_umbrales_se_leen(tmp_path: Path) -> None:
    (entry,) = ev.load_detector_thresholds(AUDIO / ev.THRESHOLDS)
    assert entry.vad == "silero"
    path = tmp_path / "umbrales.toml"
    path.write_text(
        '[[detector]]\nvad = "silero"\ntrozo_max_s = 15.2\nvoz_sin_voz_max_s = 0.5\n'
        "retraso_max_s = 0.9\ncoste_max = 0.05\n",
        encoding="utf-8",
    )
    with pytest.raises(
        ValueError, match=r"faltan \['retraso_p95_max_s'\] y sobran \['retraso_max_s'\]"
    ):
        ev.load_detector_thresholds(path)
    assert ev.load_thresholds(path) == []


def test_banco_muestra_las_metricas_del_detector(capsys: pytest.CaptureFixture[str]) -> None:
    assert ev.main(["--vad", "fake", "--asr", "fake"]) == 0
    out = capsys.readouterr().out
    assert "Detector fake:" in out
    assert "Retraso del corte p50/p95:" in out
    assert "más largo" in out


# ------------------------------------------------------------------ medición sostenida


def test_sostenida_da_vueltas_hasta_los_minutos() -> None:
    ticks = iter([0.0, 60.0, 120.0, 180.0])
    report = ev.Report("v", "a", ())
    printed: list[str] = []
    laps = ev.sustain(
        lambda: report,
        3,
        clock=lambda: next(ticks),
        on_lap=lambda n, lap: printed.append(ev.format_lap(n, lap)),
    )
    assert [lap.elapsed for lap in laps] == [60.0, 120.0, 180.0]
    assert len(printed) == 3
    assert printed[0].startswith("Vuelta   1  00:01:00")
    summary = ev.format_sustained(laps)
    assert summary.splitlines()[0] == "3 vueltas en 00:03:00."
    assert "Vuelta   3" in summary.splitlines()[2]


def test_sostenida_siempre_da_una_vuelta() -> None:
    ticks = iter([0.0, 0.5])
    laps = ev.sustain(lambda: ev.Report("v", "a", ()), 0, clock=lambda: next(ticks))
    assert len(laps) == 1


def test_sostenida_por_la_orden(capsys: pytest.CaptureFixture[str]) -> None:
    assert ev.main(["--vad", "fake", "--asr", "fake", "--minutos", "0"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Vuelta   1")
    assert "1 vueltas en" in out


def test_sostenida_con_errores_falla(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    clip = ev.Clip("c", "c.wav", "limpio", (), 1.0, "hola", "")
    broken = ev.Report("v", "a", (ev.ClipResult(clip, "", (), 2),))

    def prepare(*_: object) -> Callable[[], ev.Report]:
        return lambda: broken

    monkeypatch.setattr(ev, "prepare", prepare)
    assert ev.main(["--minutos", "0"]) == 1
    assert "2 errores" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["nan", "inf", "-1", "media hora"])
def test_sostenida_minutos_no_validos(value: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        ev.main(["--minutos", value])
    assert exit_info.value.code == 2
    assert "no es un número de minutos válido" in capsys.readouterr().err
