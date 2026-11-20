"""Seed the auth-on e2e server: `python scripts/e2e_auth_seed.py DATA_DIR`.

Creates project "Auth Tower" with an owner and a viewer, a user outside it, a revoked token, and writes
the plain tokens to DATA_DIR/tokens.json (test-only data dir, gitignored).
"""

import json
import os
import sys
from pathlib import Path

from sqlalchemy import select

data_dir = Path(sys.argv[1])
os.environ["AXIOM_DATA_DIR"] = str(data_dir)

from axiom.auth import hash_token  # noqa: E402
from axiom.config import load_settings  # noqa: E402
from axiom.repo.auth import api_tokens  # noqa: E402
from axiom.repo.db import get_engine, migrate  # noqa: E402
from axiom.services import auth, projects  # noqa: E402

engine = get_engine(load_settings().db_url)
migrate(engine)
project_id = projects.create_project(engine, "Auth Tower")
tokens = {}
for name, role in (("owner", "owner"), ("viewer", "viewer"), ("outsider", None), ("revoked", "owner")):
    user_id = auth.create_user(engine, name)
    if role:
        auth.set_member(engine, project_id, user_id, role)
    tokens[name] = auth.issue_token(engine, user_id, "e2e")
with engine.connect() as conn:
    revoked_id = conn.scalar(
        select(api_tokens.c.id).where(api_tokens.c.token_sha256 == hash_token(tokens["revoked"]))
    )
auth.revoke_token(engine, revoked_id)
(data_dir / "tokens.json").write_text(json.dumps({"project_id": project_id, **tokens}))
