"""Banco de audio (spec `banco-de-audio`): integridad, generación, métricas y umbrales."""

from __future__ import annotations

import dataclasses
import shutil
import subprocess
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
    SpeechSegment,
)
from meeting_copilot.core.ports import SpeechRecognizer
from scripts.banco import evaluar as ev
from scripts.banco import generar as gen

AUDIO = Path(__file__).parent / "audio"
CLIPS = ev.load_manifest(AUDIO)


def fake_synth(voice: str, text: str) -> Samples:
    """Tono de duración proporcional al texto; cada voz, en su frecuencia."""
    hz = 220.0 if voice == "Sabina" else 140.0
    return tone(len(text) * 0.07, hz=hz)


def missing_voice(voice: str, text: str) -> Samples:
    if voice == "Raul":
        msg = "No se pudo sintetizar con la voz Raul: Falta la voz Raul en Windows."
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
    wav = tmp_path / "limpio-sabina.wav"
    data = bytearray(wav.read_bytes())
    data[-1] ^= 0xFF
    wav.write_bytes(bytes(data))
    (tmp_path / "huerfano.wav").write_bytes(wav.read_bytes())
    problems = ev.integrity_problems(tmp_path)
    assert any("limpio-sabina" in p and "hash" in p for p in problems)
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
    with pytest.raises(gen.VoiceMissingError, match="Raul"):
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


def test_generar_sintesis_de_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        gen.write_wav(Path(args[args.index("-Out") + 1]), tone(0.3))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(gen.subprocess, "run", fake_run)
    samples = gen.windows_synth("Sabina", "¿Qué tal?")
    assert len(samples) == round(0.3 * SAMPLE_RATE)
    assert calls[0][calls[0].index("-Voice") + 1] == "Sabina"
    assert calls[0][calls[0].index("-Text") + 1] == "¿Qué tal?"


def test_generar_sintesis_de_windows_sin_la_voz(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 3, "", "Falta la voz Raul en Windows.\n")

    monkeypatch.setattr(gen.subprocess, "run", fake_run)
    with pytest.raises(gen.VoiceMissingError, match="Falta la voz Raul"):
        gen.windows_synth("Raul", "hola")


def test_generar_main(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(gen, "windows_synth", fake_synth)
    assert gen.main([str(tmp_path)]) == 0
    assert "9 grabaciones" in capsys.readouterr().out
    monkeypatch.setattr(gen, "windows_synth", missing_voice)
    assert gen.main([str(tmp_path / "otro")]) == 1
    assert "Falta la voz Raul" in capsys.readouterr().err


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
    assert "limpio-sabina" in capsys.readouterr().out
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
    entry = gen.Entry("x", "x.wav", "limpio", ("Sabina",), 1.0, tricky, "0")
    (tmp_path / "banco.toml").write_text(gen.render_manifest([entry]), encoding="utf-8")
    (clip,) = ev.load_manifest(tmp_path)
    assert clip.referencia == tricky
