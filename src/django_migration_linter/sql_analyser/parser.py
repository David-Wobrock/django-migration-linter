from __future__ import annotations

import sqlparse


def split_sql(sql: str) -> list[str]:
    without_comments = sqlparse.format(sql, strip_comments=True)
    statements = []
    for raw_statement in sqlparse.split(without_comments):
        cleaned = raw_statement.strip()
        if cleaned and cleaned.strip(";"):
            statements.append(cleaned)
    return statements
