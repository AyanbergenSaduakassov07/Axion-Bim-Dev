from pathlib import Path

import pytest

from axiom.repo.db import get_engine, migrate
from axiom.services import audits, gate, projects, revisions

FIXTURES = Path(__file__).parent / "fixtures" / "malformed"
UNSUPPORTED_SCHEMAS = {
    "fail-ifc101-IFC4X3": "IFC4X3",
    "fail-ifc101-IFC4X3_ADD1": "IFC4X3_ADD1",
}


@pytest.mark.parametrize("source", sorted(FIXTURES.glob("*.ifc")), ids=lambda path: path.stem)
def test_malformed_ifc_audit(source: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    model_id = projects.ensure_model(engine, "Malformed IFC", source.stem)
    files = tmp_path / "files"

    if schema := UNSUPPORTED_SCHEMAS.get(source.stem):
        with pytest.raises(ValueError, match=rf"^Unsupported schema: {schema}$"):
            revisions.ingest(engine, model_id, source, files_dir=files)
    else:
        revision_id = revisions.ingest(engine, model_id, source, files_dir=files).revision_id
        gate.set_delivery_stage(engine, revision_id, "working")
        result = audits.run_audit(engine, revision_id, files_dir=files)
        assert audits.load_audit_summary(engine, result.audit_run_id)["counts"] == result.counts

    assert "Traceback (most recent call last)" not in caplog.text
