"""Seed the auth-on e2e server: `python scripts/e2e_auth_seed.py DATA_DIR`.

Creates project "Auth Tower" with an owner and a viewer, a user outside it, a revoked token, an owner
token the browser test revokes mid-session, project "Team Tower" with password users "lead" (owner) and
"reader" (viewer), plus "joiner" (no membership) for the P21 team-login spec, and writes the plain
tokens to DATA_DIR/tokens.json.
DATA_DIR must stay outside apps/web so the Vite dev server cannot serve the token file.
"""

import json
import os
import sys
from pathlib import Path

from sqlalchemy import select

data_dir = Path(sys.argv[1])
os.environ["AXIOM_DATA_DIR"] = str(data_dir)
os.environ["AXIOM_DB_URL"] = f"sqlite:///{data_dir / 'axiom.db'}"  # never an inherited deployment DB

from axiom.auth import hash_token  # noqa: E402
from axiom.config import load_settings  # noqa: E402
from axiom.repo.auth import api_tokens  # noqa: E402
from axiom.repo.db import get_engine, migrate  # noqa: E402
from axiom.services import auth, projects  # noqa: E402

USERS = {"owner": "owner", "viewer": "viewer", "outsider": None, "revoked": "owner", "midsession": "owner"}

engine = get_engine(load_settings().db_url)
migrate(engine)
project_id = projects.create_project(engine, "Auth Tower")
tokens = {}
for name, role in USERS.items():
    user_id = auth.create_user(engine, name)
    if role:
        auth.set_member(engine, project_id, user_id, role)
    tokens[name] = auth.issue_token(engine, user_id, "e2e", max_days=load_settings().token_max_days)
with engine.connect() as conn:
    by_hash = select(api_tokens.c.id, api_tokens.c.token_sha256)
    token_ids = {sha: token_id for token_id, sha in conn.execute(by_hash)}
auth.revoke_token(engine, token_ids[hash_token(tokens["revoked"])])

# P21 team login: a separate project so member/invite changes never affect the P18b specs above
TEAM_PASSWORD = "e2e-team-password-1"  # noqa: S105 - throwaway e2e fixture, never a real credential
team_project_id = projects.create_project(engine, "Team Tower")
for name, role in {"lead": "owner", "reader": "viewer"}.items():
    user_id = auth.create_user(engine, name)
    auth.set_password(engine, user_id, name, TEAM_PASSWORD)
    auth.set_member(engine, team_project_id, user_id, role)
joiner_id = auth.create_user(engine, "joiner")  # has an account, not yet in Team Tower: joins via invite
auth.set_password(engine, joiner_id, "joiner", TEAM_PASSWORD)

seed = {
    "project_id": project_id,
    "midsession_id": token_ids[hash_token(tokens["midsession"])],
    "team_project_id": team_project_id,
    "team_password": TEAM_PASSWORD,
    **tokens,
}
(data_dir / "tokens.json").write_text(json.dumps(seed))
