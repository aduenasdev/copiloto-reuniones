"""Archivo de reuniones en Markdown (spec `archivo-de-reuniones`, ADR 0007)."""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.contracts.test_io import START, meeting

from meeting_copilot.adapters.storage import markdown_archive as md
from meeting_copilot.adapters.storage.fake import InMemoryArchive
from meeting_copilot.adapters.storage.markdown_archive import MarkdownArchive
from meeting_copilot.core.errors import MeetingFormatError
from meeting_copilot.core.model import Speaker, Utterance

MEETING_TEXT = "texto privado de la reunión"


def test_archive_guardar_nombre_y_contenido(tmp_path: Path) -> None:
    path = MarkdownArchive().save(meeting(), tmp_path)
    assert path.name == "2026-12-06 10-30 Revisión.md"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\ntitle: Revisión\nstart: 2026-12-06T10:30:00+01:00\n")
    assert "label_me: Yo\nlabel_others: Otros\n---\n" in text
    assert "- **[10:30:12] Otros:** Buenos días.\n" in text
    assert "- **[10:30:18] Yo:** Empezamos.\n" in text
    assert "\r\n" not in path.read_bytes().decode("utf-8")


def test_archive_crea_la_carpeta(tmp_path: Path) -> None:
    folder = tmp_path / "Documentos" / "Copiloto de reuniones"
    assert MarkdownArchive().save(meeting(), folder).parent == folder


def test_archive_nombre_sin_caracteres_prohibidos(tmp_path: Path) -> None:
    path = MarkdownArchive().save(meeting('¿Qué? a/b:c "d" <e>|f*\n. '), tmp_path)
    assert path.name == "2026-12-06 10-30 ¿Qué abc d ef.md"


def test_archive_titulo_vacio_solo_fecha(tmp_path: Path) -> None:
    assert MarkdownArchive().save(meeting("..."), tmp_path).name == "2026-12-06 10-30.md"


def test_archive_dos_reuniones_con_el_mismo_nombre(tmp_path: Path) -> None:
    archive = MarkdownArchive()
    first = archive.save(meeting(), tmp_path)
    second = archive.save(meeting(), tmp_path)
    third = archive.save(meeting(), tmp_path)
    assert (first.name, second.name, third.name) == (
        "2026-12-06 10-30 Revisión.md",
        "2026-12-06 10-30 Revisión (2).md",
        "2026-12-06 10-30 Revisión (3).md",
    )


def test_archive_guardar_dos_veces_un_solo_fichero(tmp_path: Path) -> None:
    archive = MarkdownArchive()
    partial = replace(meeting(), utterances=meeting().utterances[:1])
    path = archive.save(partial, tmp_path)
    again = archive.save(replace(meeting(), path=path), tmp_path)
    assert again == path
    assert [p.name for p in tmp_path.iterdir()] == [path.name]  # ni temporales ni copias
    assert len(archive.load(path).utterances) == 2


def test_archive_escritura_atomica_si_falla(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = MarkdownArchive()
    path = archive.save(meeting(), tmp_path)
    before = path.read_bytes()

    def broken(self: Path, target: Path) -> Path:
        raise OSError

    monkeypatch.setattr(Path, "replace", broken)
    with pytest.raises(OSError):
        archive.save(replace(meeting("Otra"), path=path), tmp_path)
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == [path.name]


def test_archive_ida_y_vuelta_con_simbolos(tmp_path: Path) -> None:
    tricky = Utterance(Speaker.YO, "**negrita**: sí\nsegunda línea - **[x] y:**", 3.7, 5.0)
    archive = MarkdownArchive()
    path = archive.save(replace(meeting(), utterances=(tricky,)), tmp_path)
    loaded = archive.load(path)
    assert loaded.utterances[0].text == "**negrita**: sí segunda línea - **[x] y:**"
    assert loaded.utterances[0].start == 3.0
    assert loaded.title == "Revisión"
    assert (loaded.microphone, loaded.output) == ("Micrófono", "Altavoces")
    assert (loaded.detector, loaded.recognizer, loaded.language) == ("fake", "fake", "es")
    assert loaded.duration_s == 60


def test_archive_pasa_de_medianoche(tmp_path: Path) -> None:
    late = datetime(2026, 12, 6, 23, 59, 50, tzinfo=UTC)
    phrases = (
        Utterance(Speaker.OTROS, "antes", 5.0, 6.0),
        Utterance(Speaker.YO, "después", 15.0, 16.0),
        Utterance(Speaker.YO, "al día siguiente", 86_405.0, 86_406.0),
    )
    archive = MarkdownArchive()
    path = archive.save(replace(meeting(start=late), utterances=phrases), tmp_path)
    assert [u.start for u in archive.load(path).utterances] == [5.0, 15.0, 86_405.0]


_TEXT = st.text(
    st.characters(exclude_categories=("Cs",), exclude_characters="\x00"), min_size=1, max_size=40
).filter(lambda t: md.one_line(t) != "")


@settings(max_examples=60, deadline=None)
@given(
    title=_TEXT,
    phrases=st.lists(
        st.tuples(st.sampled_from(list(Speaker)), _TEXT, st.integers(0, 20_000)), max_size=8
    ),
    offset_min=st.integers(-12 * 60, 14 * 60),
)
def test_archive_ida_y_vuelta_hypothesis(
    title: str, phrases: list[tuple[Speaker, str, int]], offset_min: int
) -> None:
    start = datetime(2026, 12, 6, 10, 30, 5, tzinfo=timezone(timedelta(minutes=offset_min)))
    utterances = tuple(
        Utterance(who, text, float(at), float(at))
        for who, text, at in sorted(phrases, key=lambda p: p[2])
    )
    original = replace(meeting(title, start), utterances=utterances)
    loaded = md.parse(md.render(original))
    assert loaded.title == md.one_line(title)
    assert loaded.started_at == start
    assert [(u.speaker, u.text, u.start) for u in loaded.utterances] == [
        (u.speaker, md.one_line(u.text), u.start) for u in utterances
    ]


def test_archive_lista_con_fichero_raro(tmp_path: Path) -> None:
    archive = MarkdownArchive()
    old = archive.save(meeting("Vieja", START - timedelta(days=1)), tmp_path)
    new = archive.save(meeting("Nueva"), tmp_path)
    odd = tmp_path / "notas.md"
    odd.write_text("# Solo unas notas\n", encoding="utf-8")
    (tmp_path / "otra cosa.txt").write_text("no es una reunión", encoding="utf-8")
    summaries = archive.summaries(tmp_path)
    assert [s.path for s in summaries] == [new, old, odd]
    assert [s.readable for s in summaries] == [True, True, False]
    assert summaries[0].duration_s == 60


def test_archive_lista_de_carpeta_que_no_existe(tmp_path: Path) -> None:
    assert MarkdownArchive().summaries(tmp_path / "no-existe") == []


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("# sin cabecera\n", "no empieza"),
        ("---\ntitle: x\n", "no termina"),
        ("---\ntitle: x\n---\n", "faltan claves"),
        (
            "---\ntitle: x\nstart: ayer\nduration_s: 1\nlabel_me: Yo\nlabel_others: Otros\n---\n",
            "ISO",
        ),
        (
            "---\ntitle: x\nstart: 2026-12-06T10:30:00\nduration_s: 1\nlabel_me: Yo\n"
            "label_others: Otros\n---\n",
            "zona horaria",
        ),
        (
            "---\ntitle: x\nstart: 2026-12-06T10:30:00+01:00\nduration_s: mucho\nlabel_me: Yo\n"
            "label_others: Otros\n---\n",
            "entero",
        ),
        (
            "---\ntitle: x\nstart: 2026-12-06T10:30:00+01:00\nduration_s: 1\nlabel_me: Yo\n"
            "label_others: Yo\n---\n",
            "iguales",
        ),
        (
            "---\ntitle: x\nstart: 2026-12-06T10:30:00+01:00\nduration_s: 1\nlabel_me: Yo\n"
            "label_others: Otros\n---\n- **[25:00:00] Yo:** hola\n",
            "imposible",
        ),
    ],
)
def test_archive_ficheros_mal_formados(text: str, error: str) -> None:
    with pytest.raises(MeetingFormatError, match=error):
        md.parse(text)


def test_archive_leer_ignora_lineas_que_no_son_frases() -> None:
    text = md.render(meeting()) + "- **[10:31:00] Alguien:** de otro hablante\nnota suelta\n"
    assert len(md.parse(text).utterances) == 2


def test_archive_fichero_que_no_es_utf8(tmp_path: Path) -> None:
    path = tmp_path / "raro.md"
    path.write_bytes(b"---\ntitle: \xff\n")
    with pytest.raises(MeetingFormatError, match="UTF-8"):
        MarkdownArchive().load(path)
    assert not MarkdownArchive().summaries(tmp_path)[0].readable


def test_archive_logs_sin_titulo_ni_texto(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    secret = replace(
        meeting(MEETING_TEXT), utterances=(Utterance(Speaker.YO, MEETING_TEXT, 0.0, 1.0),)
    )
    archive = MarkdownArchive()
    path = archive.save(secret, tmp_path)
    archive.load(path)
    archive.summaries(tmp_path)
    archive.delete(path)
    assert not path.exists()
    assert "guardada" in caplog.text
    assert "borrada" in caplog.text
    assert MEETING_TEXT not in caplog.text


def test_archive_falso_errores(tmp_path: Path) -> None:
    archive = InMemoryArchive()
    broken = tmp_path / "rota.md"
    archive.broken.add(broken)
    with pytest.raises(MeetingFormatError):
        archive.load(broken)
    assert not archive.summaries(tmp_path)[0].readable
    archive.delete(broken)
    with pytest.raises(FileNotFoundError):
        archive.delete(broken)


# ------------------------------------------------------------------ resumen (spec `resumen`)

SUMMARY = "### Decisiones\n- Subir el precio\n\n### Tareas\n- Ninguna\n\n### Temas\n- Precios"


def with_summary(summary: str = SUMMARY) -> md.Meeting:
    return replace(
        meeting(),
        summary=summary,
        summary_model="Qwen3.5 4B",
        label_summary="Resumen",
        label_transcript="Transcripción",
    )


def test_archive_guardar_con_resumen(tmp_path: Path) -> None:
    text = MarkdownArchive().save(with_summary(), tmp_path).read_text(encoding="utf-8")
    assert (
        "summary_model: Qwen3.5 4B\nlabel_summary: Resumen\nlabel_transcript: Transcripción\n"
        in text
    )
    head, _, phrases = text.partition("## Transcripción\n")
    assert "## Resumen\n\n### Decisiones\n- Subir el precio\n" in head
    assert "- **[10:30:12] Otros:** Buenos días.\n" in phrases
    assert "Buenos días" not in head


def test_archive_sin_resumen_igual_que_antes(tmp_path: Path) -> None:
    plain = MarkdownArchive().save(meeting(), tmp_path / "a").read_text(encoding="utf-8")
    labelled = replace(meeting(), label_summary="Resumen", label_transcript="Transcripción")
    again = MarkdownArchive().save(labelled, tmp_path / "b").read_text(encoding="utf-8")
    assert again == plain
    assert "summary" not in plain
    assert "## " not in plain


def test_archive_ida_y_vuelta_con_resumen(tmp_path: Path) -> None:
    archive = MarkdownArchive()
    original = with_summary()
    loaded = archive.load(archive.save(original, tmp_path))
    assert loaded.summary == SUMMARY
    assert loaded.summary_model == "Qwen3.5 4B"
    assert (loaded.label_summary, loaded.label_transcript) == ("Resumen", "Transcripción")
    assert loaded.utterances == md.parse(md.render(meeting())).utterances


def test_archive_resumen_que_parece_una_frase(tmp_path: Path) -> None:
    tricky = "- **[10:00:00] Yo:** algo\n## Transcripción\n- Fin"
    archive = MarkdownArchive()
    loaded = archive.load(archive.save(with_summary(tricky), tmp_path))
    assert loaded.summary == tricky
    assert loaded.utterances == md.parse(md.render(meeting())).utterances


def test_archive_fichero_de_antes_sin_resumen(tmp_path: Path) -> None:
    archive = MarkdownArchive()
    loaded = archive.load(archive.save(meeting(), tmp_path))
    assert (loaded.summary, loaded.summary_model, loaded.label_summary) == ("", "", "")


def test_archive_apartados_que_no_cuadran() -> None:
    text = md.render(with_summary())
    # Sin el apartado de la transcripción: todo el cuerpo son frases y no hay resumen.
    broken = text.replace("## Transcripción\n", "")
    loaded = md.parse(broken)
    assert loaded.summary == ""
    assert len(loaded.utterances) == len(meeting().utterances)
    # La transcripción antes que el resumen: tampoco.
    swapped = text.replace("## Resumen\n", "## X\n").replace("## Transcripción\n", "## Resumen\n")
    swapped = swapped.replace("## X\n", "## Transcripción\n")
    assert md.parse(swapped).summary == ""
