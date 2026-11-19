"""Entry points for local governed queries and the public vocabulary catalogue."""

from sqlalchemy import Engine

from axiom.query import QueryResult, ReadQuery, execute
from axiom.vocab import builtin_packs, get_pack


def list_packs() -> list[dict]:
    return [
        {
            "ref": pack.ref,
            "title": pack.title,
            "source_kind": pack.source.kind,
            "digest": pack.digest,
            "terms": pack.terms,
            "fields": pack.fields,
        }
        for pack in builtin_packs()
    ]


def query(engine: Engine, project_id: int, body: ReadQuery) -> QueryResult:
    try:
        pack = get_pack(body.pack)
    except KeyError as e:
        raise LookupError(e.args[0]) from e
    return execute(engine, project_id, pack, body)
