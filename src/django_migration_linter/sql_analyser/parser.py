from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TypeVar

import sqlglot
import sqlparse
from sqlglot import exp
from sqlglot.errors import SqlglotError

logging.getLogger("sqlglot").setLevel(logging.ERROR)

E = TypeVar("E", bound=exp.Expr)


@dataclass(frozen=True)
class Statement:
    sql: str
    tree: exp.Expr | None

    @property
    def table(self) -> str | None:
        if self.tree is None:
            return None
        table = self.tree.find(exp.Table)
        return table.name if table else None

    def alter_actions(self, *types: type[E]) -> list[E]:
        if not isinstance(self.tree, exp.Alter):
            return []
        actions = self.tree.args.get("actions") or []
        return [action for action in actions if isinstance(action, types)]


def split_sql(sql: str) -> list[str]:
    """
    Split a multiline SQL string.
    Removes comments, and returns one item per SQL statement.
    """
    without_comments = sqlparse.format(sql, strip_comments=True)
    return [
        statement.strip()
        for statement in sqlparse.split(without_comments)
        if statement.strip().strip(";")
    ]


def parse_statements(
    sql_statements: list[str], dialect: str | None = None
) -> list[Statement]:
    statements = []
    for raw in sql_statements:
        for sql in split_sql(raw):
            tree: exp.Expr | None
            try:
                tree = sqlglot.parse_one(sql, read=dialect)
            except SqlglotError:
                # sqlglot fails on PostgreSQL `COMMENT ON <obj> <name> ON <table>`.
                if dialect == "postgres" and sql.upper().startswith("COMMENT ON "):
                    tree = exp.Command(
                        this="COMMENT", expression=exp.Literal.string(sql)
                    )
                else:
                    tree = None
            statements.append(Statement(sql=sql, tree=tree))
    return statements
