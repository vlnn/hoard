from __future__ import annotations

import sqlite3
import sys

from hoard import _fold, _journal
from hoard._index import EVERYTHING
from hoard.contract import Context, Kind, as_outcome


def everything_known(con: sqlite3.Connection, kind: Kind, ctx: Context) -> list:
    return [row.found for row in _fold.fold(con, kind, ctx, con.execute(EVERYTHING).fetchall())]


def gathered(con: sqlite3.Connection, kind: Kind, ctx: Context) -> tuple:
    verb = kind.verbs[kind.gather]
    try:
        return tuple(as_outcome(verb.run(everything_known(con, kind, ctx), ctx)).changes)
    except Exception as error:
        print(f"gather: {error!r}", file=sys.stderr)
        return ()


def run(con: sqlite3.Connection, kind: Kind, ctx: Context) -> None:
    if kind.gather is None:
        return
    changes = gathered(con, kind, ctx)
    if changes:
        _journal.record(con, kind.gather, changes, kind.verbs[kind.gather].undoable)
        con.commit()
