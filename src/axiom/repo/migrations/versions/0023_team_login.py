"""Add passwords, session expiry and single-use project invites."""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.Text()))
    with op.batch_alter_table("api_tokens") as batch:
        batch.add_column(sa.Column("kind", sa.Text(), nullable=False, server_default="api"))
        batch.add_column(sa.Column("expires_at", sa.DateTime(timezone=True)))
        batch.create_check_constraint("ck_api_tokens_kind", "kind IN ('api', 'session')")
    op.create_table(
        "invites",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("code_sha256", sa.CHAR(64), nullable=False, unique=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("used_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.CheckConstraint("role IN ('viewer', 'editor', 'owner')", name="ck_invites_role"),
    )
    op.create_index("ix_invites_project_id", "invites", ["project_id"])
    if op.get_bind().dialect.name == "sqlite":
        op.execute(
            sa.DDL("""
        CREATE TRIGGER revoke_sessions_on_disable AFTER UPDATE OF disabled_at ON users
        WHEN OLD.disabled_at IS NULL AND NEW.disabled_at IS NOT NULL
        BEGIN
            UPDATE api_tokens SET revoked_at = CURRENT_TIMESTAMP
            WHERE user_id = NEW.id AND kind = 'session' AND revoked_at IS NULL;
        END
    """)
        )
    else:
        op.execute(
            sa.DDL("""
            CREATE FUNCTION revoke_sessions_on_disable() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                UPDATE api_tokens SET revoked_at = CURRENT_TIMESTAMP
                WHERE user_id = NEW.id AND kind = 'session' AND revoked_at IS NULL;
                RETURN NEW;
            END $$
        """)
        )
        op.execute(
            sa.DDL("""
            CREATE TRIGGER revoke_sessions_on_disable AFTER UPDATE OF disabled_at ON users
            FOR EACH ROW WHEN (OLD.disabled_at IS NULL AND NEW.disabled_at IS NOT NULL)
            EXECUTE FUNCTION revoke_sessions_on_disable()
        """)
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        op.execute(sa.DDL("DROP TRIGGER revoke_sessions_on_disable"))
    else:
        op.execute(sa.DDL("DROP TRIGGER revoke_sessions_on_disable ON users"))
        op.execute(sa.DDL("DROP FUNCTION revoke_sessions_on_disable()"))
    op.drop_table("invites")
    tokens = sa.table("api_tokens", sa.column("kind"), sa.column("expires_at"), sa.column("revoked_at"))
    # The previous schema cannot enforce expiration.
    op.execute(
        tokens.update()
        .where(
            tokens.c.revoked_at.is_(None),
            sa.or_(tokens.c.kind == "session", tokens.c.expires_at.is_not(None)),
        )
        .values(revoked_at=sa.func.now())
    )
    with op.batch_alter_table("api_tokens") as batch:
        batch.drop_constraint("ck_api_tokens_kind", type_="check")
        batch.drop_column("expires_at")
        batch.drop_column("kind")
    op.drop_column("users", "password_hash")
