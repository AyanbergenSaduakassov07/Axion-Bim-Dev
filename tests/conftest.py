from pathlib import Path

import ifcopenshell.api.owner
import pytest
import yaml

from tests.fixtures.factory import build_fixture

EXPECTED_DIR = Path(__file__).parent / "fixtures" / "expected"


@pytest.fixture(scope="session")
def fixture_dir(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("ifc")


@pytest.fixture(scope="session")
def ifc_path(fixture_dir):
    """Return a builder: ifc_path("clean") -> Path to the generated IFC (built once per session)."""
    cache: dict[str, Path] = {}

    def _get(name: str) -> Path:
        if name not in cache:
            cache[name] = build_fixture(name, fixture_dir)
        return cache[name]

    return _get


def load_expected(name: str) -> dict:
    return yaml.safe_load((EXPECTED_DIR / f"{name}.yaml").read_text())


_CONFORMANCE: dict = {}


@pytest.fixture(autouse=True)
def _no_ambient_gemini_key(monkeypatch):
    """A developer's shell GEMINI_API_KEY would make the copilot look configured; tests opt in explicitly."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


@pytest.fixture(autouse=True)
def _memo_conformance(monkeypatch):
    """Speed only: audits in tests reuse one validator run per file content. tests/test_conformance.py
    calls the adapter directly, and tests that patch schema_check.validate_file override this."""
    from axiom import schema_check  # noqa: PLC0415
    from axiom.extract import file_sha256  # noqa: PLC0415

    real = schema_check.validate_file

    def memo(path, **kw):
        key = (file_sha256(path), tuple(sorted(kw.items())))
        if key not in _CONFORMANCE:
            _CONFORMANCE[key] = real(path, **kw)
        return _CONFORMANCE[key]

    monkeypatch.setattr(schema_check, "validate_file", memo)


@pytest.fixture(autouse=True)
def _restore_owner_settings():
    """IFC2X3 test models patch the global owner settings; leave them as found for other tests."""
    settings = ifcopenshell.api.owner.settings
    saved = (settings.get_user, settings.get_application)
    yield
    settings.get_user, settings.get_application = saved
