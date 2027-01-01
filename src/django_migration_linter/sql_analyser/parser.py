from __future__ import annotations

from dataclasses import dataclass

import sqlparse


@dataclass(frozen=True)
class Statement:
    raw_sql: str


def parse_sql_statements(sql_statements: list[str]) -> list[Statement]:
    statements = []
    for raw in sql_statements:
        for sql in split_sql(raw):
            statements.append(Statement(raw_sql=sql))
    return statements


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
