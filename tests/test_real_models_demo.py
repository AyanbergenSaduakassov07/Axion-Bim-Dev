"""The real-model demo seed never uploads the same building twice."""

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def seed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setattr(sys, "argv", ["real_models_demo.py", str(tmp_path), str(tmp_path / "out.json")])
    spec = importlib.util.spec_from_file_location("real_models_demo", ROOT / "scripts/real_models_demo.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_rejects_same_bytes_under_another_name(seed, tmp_path: Path) -> None:
    castle, renamed = tmp_path / "castle.ifc", tmp_path / "IFC_Schependomlaan.ifc"
    castle.write_bytes(b"ISO-10303-21;castle")
    renamed.write_bytes(b"ISO-10303-21;castle")
    seen: dict[str, str] = {}
    assert seed._check_unique("Castle / ARC", castle, seen)
    assert not seed._check_unique("European / Schependomlaan", renamed, seen)
    assert seed.LOG[-1]["step"] == "duplicate file"


def test_same_model_may_list_a_file_once_per_revision(seed, tmp_path: Path) -> None:
    f = tmp_path / "a.ifc"
    f.write_bytes(b"x")
    seen: dict[str, str] = {}
    assert seed._check_unique("P / M", f, seen)
    assert seed._check_unique("P / M", f, seen)


def test_no_file_is_listed_under_two_models(seed) -> None:
    owner: dict[str, str] = {}
    for title, spec in seed.PROJECTS.items():
        for model, files in spec.items():
            if model == "_std":
                continue
            for f in files:  # full path: different projects each have their own arc.ifc
                assert owner.setdefault(f, f"{title} / {model}") == f"{title} / {model}", f


def test_missing_file_fails_its_step_without_raising(seed, tmp_path: Path) -> None:
    assert not seed._check_unique("P / M", tmp_path / "gone.ifc", {})
    assert seed.LOG[-1]["step"] == "missing file"
