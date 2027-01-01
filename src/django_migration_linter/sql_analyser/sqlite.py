from __future__ import annotations

import re
from typing import ClassVar

from .base import (
    BaseAnalyser,
    Check,
    DropTableCheck,
    NotNullCheck,
    RenameTableCheck,
    TransactionCheck,
)
from .parser import Statement


class SqliteRenameTableCheck(RenameTableCheck):
    def check(self, statement: Statement) -> bool:
        return bool(
            re.search("ALTER TABLE .* RENAME TO", statement.raw_sql)
            and "__old" not in statement.raw_sql
            and "new__" not in statement.raw_sql
        )


class SqliteDropTableCheck(TransactionCheck):
    code = DropTableCheck.code
    message = DropTableCheck.message

    def check(self, statements: list[Statement]) -> bool:
        # TODO: improve to detect that the table names overlap
        return any(s.raw_sql.startswith("DROP TABLE") for s in statements) and not any(
            s.raw_sql.startswith("CREATE TABLE") for s in statements
        )


class SqliteNotNullCheck(NotNullCheck):
    def check(self, statements: list[Statement]) -> bool:
        return any(
            re.search("NOT NULL(?! PRIMARY)(?! DEFAULT)", s.raw_sql) for s in statements
        ) and any(
            re.search("ALTER TABLE .* RENAME TO", s.raw_sql)
            and ("__old" in s.raw_sql or "new__" in s.raw_sql)
            for s in statements
        )


class SqliteAnalyser(BaseAnalyser):
    dialect = "sqlite"

    specific_migration_checks: ClassVar[list[Check]] = [
        SqliteRenameTableCheck(),
        SqliteDropTableCheck(),
        SqliteNotNullCheck(),
    ]

    @staticmethod
    def detect_table(sql: list[str] | str) -> str | None:
        if isinstance(sql, str):
            regex_result = re.search("TABLE [`\"'](.*?)[`\"']", sql, re.IGNORECASE)
            if regex_result:
                return regex_result.group(1)
            regex_result = re.search("ON [`\"'](.*?)[`\"']", sql, re.IGNORECASE)
            if regex_result:
                return regex_result.group(1)
        return None
