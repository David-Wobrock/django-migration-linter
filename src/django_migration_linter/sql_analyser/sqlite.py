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


class SqliteRenameTableCheck(RenameTableCheck):
    def check(self, sql: str) -> bool:
        return bool(
            re.search("ALTER TABLE .* RENAME TO", sql)
            and "__old" not in sql
            and "new__" not in sql
        )


class SqliteDropTableCheck(TransactionCheck):
    code = DropTableCheck.code
    message = DropTableCheck.message

    def check(self, sql_statements: list[str]) -> bool:
        # TODO: improve to detect that the table names overlap
        return any(sql.startswith("DROP TABLE") for sql in sql_statements) and not any(
            sql.startswith("CREATE TABLE") for sql in sql_statements
        )


class SqliteNotNullCheck(NotNullCheck):
    def check(self, sql_statements: list[str]) -> bool:
        return any(
            re.search("NOT NULL(?! PRIMARY)(?! DEFAULT)", sql) for sql in sql_statements
        ) and any(
            re.search("ALTER TABLE .* RENAME TO", sql)
            and ("__old" in sql or "new__" in sql)
            for sql in sql_statements
        )


class SqliteAnalyser(BaseAnalyser):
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
