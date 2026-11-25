"""Pure role checks and opaque credentials."""

import hmac
import secrets
from base64 import b64decode, b64encode
from dataclasses import dataclass
from datetime import timedelta
from hashlib import scrypt, sha256
from typing import Literal

Role = Literal["viewer", "editor", "owner"]
Action = Literal["read", "write", "approve", "admin"]
TokenKind = Literal["api", "session"]
REQUIRED: dict[Action, Role] = {"read": "viewer", "write": "editor", "approve": "owner", "admin": "owner"}
_ROLE_ORDER: dict[Role, int] = {"viewer": 0, "editor": 1, "owner": 2}
SESSION_WINDOW = timedelta(hours=12)
SESSION_LIFETIME = timedelta(days=7)
_SCRYPT_PARAMS = "scrypt$32768$8$1"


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


def new_invite_code() -> str:
    return "axi_" + secrets.token_urlsafe(32)


def validate_password(name: str, password: str) -> None:
    if not 12 <= len(password) <= 128 or password == name:
        raise ValueError("Password must be 12–128 characters and differ from the user name")


def _password_key(password: str, salt: bytes) -> bytes:
    return scrypt(
        password[:129].encode("utf-8", errors="surrogatepass"),
        salt=salt,
        n=2**15,
        r=8,
        p=1,
        dklen=64,
        maxmem=64 * 1024 * 1024,
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = _password_key(password, salt)
    return "$".join((_SCRYPT_PARAMS, b64encode(salt).decode("ascii"), b64encode(key).decode("ascii")))


def verify_password(password: str, password_hash: str) -> bool:
    try:
        params, salt_b64, key_b64 = password_hash.rsplit("$", 2)
        salt, key = b64decode(salt_b64, validate=True), b64decode(key_b64, validate=True)
    except ValueError:
        return False
    if params != _SCRYPT_PARAMS or len(salt) != 16 or len(key) != 64:
        return False
    return hmac.compare_digest(_password_key(password, salt), key)
