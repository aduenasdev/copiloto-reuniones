"""Comprobador de mensajes de commit."""

from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from scripts import check_commit_msg as ccm


def no_change(_: str) -> bool:
    return False


def any_change(_: str) -> bool:
    return True


def test_mensaje_convencional_valido() -> None:
    assert ccm.check("feat(audio): captura del micrófono\n", None, no_change) == []


def test_mensaje_sin_formato_rechazado() -> None:
    errors = ccm.check("arreglos varios\n", None, no_change)
    assert len(errors) == 1
    assert "formato convencional" in errors[0]


def test_primera_linea_demasiado_larga() -> None:
    errors = ccm.check("fix: " + "x" * 120, None, no_change)
    assert "máximo" in errors[0]


@pytest.mark.parametrize(
    "header",
    ["Merge branch 'main' into feat/x", 'Revert "feat: algo"', "fixup! feat: algo"],
)
def test_commits_de_git_exentos(header: str) -> None:
    assert ccm.check(header, "feat/x", any_change) == []


def test_mensaje_vacio_o_solo_comentarios() -> None:
    assert ccm.check("# comentario\n\n", None, no_change) == ["El mensaje está vacío."]


def test_quita_comentarios_y_diff_verbose() -> None:
    message = (
        "feat: algo\n# comentario\n# ------------------------ >8 ------------------------\ndiff"
    )
    assert ccm.clean(message) == "feat: algo"


def test_rama_de_cambio_sin_trailer_rechazada() -> None:
    errors = ccm.check("feat(base): algo\n", "feat/base-del-proyecto", any_change)
    assert errors == [
        "Falta el trailer «OpenSpec-Change: base-del-proyecto»: la rama es de ese cambio."
    ]


def test_rama_de_cambio_con_trailer_correcto() -> None:
    message = "feat(base): algo\n\nCuerpo.\n\nOpenSpec-Change: base-del-proyecto\n"
    assert ccm.check(message, "feat/base-del-proyecto", any_change) == []


def test_trailer_con_otro_id_rechazado() -> None:
    message = "fix: algo\n\nOpenSpec-Change: otro-cambio\n"
    errors = ccm.check(message, "fix/base-del-proyecto", any_change)
    assert "«base-del-proyecto»" in errors[0]


def test_rama_sin_cambio_de_openspec_no_pide_trailer() -> None:
    assert ccm.check("docs: errata\n", "fix/errata", no_change) == []


def test_cambio_existente_activo_y_archivado(tmp_path: Path) -> None:
    changes = tmp_path / "openspec" / "changes"
    (changes / "activo").mkdir(parents=True)
    (changes / "archive" / "2026-12-06-base-del-proyecto").mkdir(parents=True)
    assert ccm.change_exists(tmp_path, "activo")
    assert ccm.change_exists(tmp_path, "base-del-proyecto")
    assert not ccm.change_exists(tmp_path, "proyecto")
    assert not ccm.change_exists(tmp_path, "inexistente")


def test_main_con_fichero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_branch(_root: Path) -> None:
        return None

    monkeypatch.setattr(ccm, "current_branch", no_branch)
    good, bad = tmp_path / "bueno", tmp_path / "malo"
    good.write_text("chore: algo\n", encoding="utf-8")
    bad.write_text("algo\n", encoding="utf-8")
    assert ccm.main(["x", str(good)]) == 0
    assert ccm.main(["x", str(bad)]) == 1
    assert ccm.main(["x"]) == 2


def test_rama_actual_se_lee_de_git() -> None:
    branch = ccm.current_branch(Path(__file__).resolve().parents[1])
    assert branch is None or branch != ""


description = st.text(
    alphabet=st.characters(categories=("L", "N", "Zs"), exclude_characters="\n\r"),
    min_size=1,
    max_size=60,
).filter(lambda s: not s[0].isspace())


@given(kind=st.sampled_from(ccm.TYPES), text=description)
def test_cualquier_tipo_valido_con_descripcion_pasa(kind: str, text: str) -> None:
    assert ccm.check(f"{kind}: {text}", None, no_change) == []


@given(text=st.text(alphabet=st.characters(categories=("L",)), min_size=1, max_size=40))
def test_sin_dos_puntos_nunca_pasa(text: str) -> None:
    assert ccm.check(text, None, no_change) != []
