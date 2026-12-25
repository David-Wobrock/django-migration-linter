from __future__ import annotations

import sqlparse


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
