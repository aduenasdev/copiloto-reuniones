"""Genera el banco de audio: voces de Windows, mezcla con semilla fija, WAV y manifiesto con hashes.

Uso: `just banco-generar`. Sintetiza todo antes de escribir: si falta una voz, no toca el banco.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import wave
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from meeting_copilot.adapters.audio.wav_file import read_wav
from meeting_copilot.core.model import SAMPLE_RATE, Samples
from scripts.banco import utf8_output

ROOT = Path(__file__).resolve().parents[2]
AUDIO_DIR = ROOT / "tests" / "audio"
MANIFEST = "banco.toml"
TTS_SCRIPT = Path(__file__).with_name("tts.ps1")
TYPES = ("limpio", "dificil", "sin-voz")
EDGE_SECONDS = 0.5

Synth = Callable[[str, str], Samples]
"""(voz, texto) -> muestras de 16 kHz mono."""

# Textos de reunión inventados y sin cifras: «quince» frente a «15» no debe contar como error.
PHRASES: dict[str, tuple[str, str]] = {
    "s1": (
        "Sabina",
        "Buenos días a todos. Hoy revisamos el estado del proyecto y las tareas pendientes "
        "de esta semana.",
    ),
    "s2": (
        "Sabina",
        "¿Alguien tiene dudas sobre la entrega del informe? Si no, pasamos al siguiente punto.",
    ),
    "s3": (
        "Sabina",
        "De acuerdo. Entonces queda pendiente la revisión del presupuesto y la reunión con el "
        "equipo de diseño.",
    ),
    "r1": (
        "Raul",
        "Yo he terminado la integración con el sistema de facturación, pero faltan las pruebas "
        "de rendimiento.",
    ),
    "r2": (
        "Raul",
        "Propongo que lo revisemos el jueves por la tarde, cuando tengamos los datos del cliente.",
    ),
}


@dataclass(frozen=True, slots=True)
class Recording:
    id: str
    tipo: str
    voces: tuple[str, ...]
    referencia: str
    samples: Samples


@dataclass(frozen=True, slots=True)
class Entry:
    id: str
    fichero: str
    tipo: str
    voces: tuple[str, ...]
    duracion: float
    referencia: str
    sha256: str


# ------------------------------------------------------------------ señal


def silence(seconds: float) -> Samples:
    return np.zeros(round(seconds * SAMPLE_RATE), dtype=np.float32)


def concat(*parts: Samples) -> Samples:
    return np.concatenate(parts).astype(np.float32)


def pad(samples: Samples, seconds: float = EDGE_SECONDS) -> Samples:
    return concat(silence(seconds), samples, silence(seconds))


def rms(samples: Samples) -> float:
    if len(samples) == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))


def scale_db(samples: Samples, db: float) -> Samples:
    return (samples * np.float32(10 ** (db / 20))).astype(np.float32)


def limit(samples: Samples, peak: float = 0.99) -> Samples:
    """Baja el volumen si la mezcla se sale de [-1, 1]."""
    top = float(np.max(np.abs(samples))) if len(samples) else 0.0
    return samples if top <= peak else (samples * np.float32(peak / top)).astype(np.float32)


def overlap(first: Samples, second: Samples, seconds: float) -> Samples:
    """`second` empieza `seconds` antes de que acabe `first`."""
    start = max(len(first) - round(seconds * SAMPLE_RATE), 0)
    out = np.zeros(max(len(first), start + len(second)), dtype=np.float32)
    out[: len(first)] += first
    out[start : start + len(second)] += second
    return limit(out)


def pink_noise(seconds: float, rms_dbfs: float, seed: int) -> Samples:
    """Ruido rosa (1/f) con semilla fija y el valor eficaz pedido, en dBFS."""
    n = round(seconds * SAMPLE_RATE)
    if n == 0:
        return silence(0)
    spectrum = np.fft.rfft(np.random.default_rng(seed).standard_normal(n))
    freqs = np.fft.rfftfreq(n)
    freqs[0] = freqs[1] if n > 1 else 1.0
    noise = np.fft.irfft(spectrum / np.sqrt(freqs), n)
    noise *= 10 ** (rms_dbfs / 20) / float(np.sqrt(np.mean(noise**2)))
    return noise.astype(np.float32)


def add_noise(
    speech: Samples, snr_db: float, seed: int, reference: Samples | None = None
) -> Samples:
    """Suma ruido rosa con la relación señal-ruido pedida, medida sobre `reference` (la voz sin
    los silencios de los bordes) si se da, o sobre `speech`."""
    level = rms(speech if reference is None else reference)
    noise_db = 20 * np.log10(max(level, 1e-9)) - snr_db
    return limit(speech + pink_noise(len(speech) / SAMPLE_RATE, noise_db, seed))


# ------------------------------------------------------------------ banco


def build_recordings(synth: Synth) -> list[Recording]:
    """Todas las grabaciones, sintetizadas en memoria. No escribe nada."""
    voice: dict[str, Samples] = {key: synth(name, text) for key, (name, text) in PHRASES.items()}
    text = {key: phrase for key, (_, phrase) in PHRASES.items()}
    largo = synth("Sabina", " ".join([text["s1"], text["s2"], text["s3"]]))
    return [
        Recording("limpio-sabina", "limpio", ("Sabina",), text["s1"], pad(voice["s1"])),
        Recording("limpio-raul", "limpio", ("Raul",), text["r1"], pad(voice["r1"])),
        Recording(
            "pausas",
            "limpio",
            ("Sabina", "Raul"),
            f"{text['s2']} {text['r2']}",
            pad(concat(voice["s2"], silence(1.5), voice["r2"])),
        ),
        Recording(
            "largo", "limpio", ("Sabina",), f"{text['s1']} {text['s2']} {text['s3']}", pad(largo)
        ),
        Recording(
            "voz-con-ruido",
            "dificil",
            ("Raul",),
            text["r2"],
            add_noise(pad(voice["r2"]), snr_db=10, seed=1, reference=voice["r2"]),
        ),
        Recording(
            "solapado",
            "dificil",
            ("Sabina", "Raul"),
            f"{text['s3']} {text['r1']}",
            pad(overlap(voice["s3"], voice["r1"], seconds=1.0)),
        ),
        Recording("voz-baja", "dificil", ("Sabina",), text["s2"], pad(scale_db(voice["s2"], -20))),
        Recording("silencio", "sin-voz", (), "", silence(8.0)),
        Recording("ruido", "sin-voz", (), "", pink_noise(8.0, rms_dbfs=-40, seed=2)),
    ]


def write_wav(path: Path, samples: Samples) -> None:
    pcm = np.clip(np.round(samples * 32767), -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm.tobytes())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _toml_string(value: str) -> str:
    # El escape de JSON es válido en las cadenas básicas de TOML, salvo U+007F, que TOML prohíbe.
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def render_manifest(entries: Sequence[Entry]) -> str:
    lines = [
        "# Generado por `just banco-generar`. No se edita a mano: se regenera.",
        "# Voz sintética de Windows (Sabina y Raúl, es-MX) con textos inventados;"
        " sin personas reales.",
        "",
    ]
    for entry in entries:
        voces = ", ".join(_toml_string(v) for v in entry.voces)
        lines += [
            "[[grabacion]]",
            f"id = {_toml_string(entry.id)}",
            f"fichero = {_toml_string(entry.fichero)}",
            f"tipo = {_toml_string(entry.tipo)}",
            f"voces = [{voces}]",
            f"duracion = {entry.duracion:.2f}",
            f"referencia = {_toml_string(entry.referencia)}",
            f"sha256 = {_toml_string(entry.sha256)}",
            "",
        ]
    return "\n".join(lines)


def generate(audio_dir: Path, synth: Synth) -> list[Entry]:
    """Regenera el banco en `audio_dir`: WAV, manifiesto y borrado de los WAV que ya no están."""
    recordings = build_recordings(synth)  # si falta una voz, falla aquí, antes de escribir
    audio_dir.mkdir(parents=True, exist_ok=True)
    entries: list[Entry] = []
    for rec in recordings:
        path = audio_dir / f"{rec.id}.wav"
        write_wav(path, rec.samples)
        entries.append(
            Entry(
                rec.id,
                path.name,
                rec.tipo,
                rec.voces,
                round(len(rec.samples) / SAMPLE_RATE, 2),
                rec.referencia,
                sha256(path),
            )
        )
    keep = {entry.fichero for entry in entries}
    for stale in audio_dir.glob("*.wav"):
        if stale.name not in keep:
            stale.unlink()
    (audio_dir / MANIFEST).write_text(render_manifest(entries), encoding="utf-8", newline="\n")
    return entries


class VoiceMissingError(RuntimeError):
    """Falta una voz de Windows."""


def windows_synth(voice: str, text: str) -> Samples:
    """Sintetiza con `tts.ps1` (WinRT) y devuelve las muestras."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "frase.wav"
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(TTS_SCRIPT),
                "-Voice",
                voice,
                "-Text",
                text,
                "-Out",
                str(out),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0 or not out.exists():
            detail = result.stderr.strip() or f"código {result.returncode}"
            msg = f"No se pudo sintetizar con la voz {voice}: {detail}"
            raise VoiceMissingError(msg)
        return read_wav(out)


def main(argv: Sequence[str] | None = None) -> int:
    utf8_output()
    audio_dir = Path(argv[0]) if argv else AUDIO_DIR
    try:
        entries = generate(audio_dir, windows_synth)
    except VoiceMissingError as exc:
        print(exc, file=sys.stderr)
        return 1
    total = sum(entry.duracion for entry in entries)
    print(f"Banco regenerado en {audio_dir}: {len(entries)} grabaciones, {total:.1f} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
