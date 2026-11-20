"""Pure role checks and opaque credentials."""

import secrets
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal

Role = Literal["viewer", "editor", "owner"]
Action = Literal["read", "write", "approve", "admin"]
REQUIRED: dict[Action, Role] = {"read": "viewer", "write": "editor", "approve": "owner", "admin": "owner"}
_ROLE_ORDER: dict[Role, int] = {"viewer": 0, "editor": 1, "owner": 2}


@dataclass(frozen=True)
class User:
    id: int
    name: str


def allows(role: Role | None, action: Action) -> bool:
    return role is not None and _ROLE_ORDER.get(role, -1) >= _ROLE_ORDER[REQUIRED[action]]


def new_token() -> str:
    return "axm_" + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()
