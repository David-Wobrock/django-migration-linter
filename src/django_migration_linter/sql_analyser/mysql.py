from __future__ import annotations

import re
from typing import ClassVar

from .base import AlterColumnCheck, BaseAnalyser, Check
from .parser import Statement


class MySqlAlterColumnCheck(AlterColumnCheck):
    def check(self, statement: Statement) -> bool:
        return bool(
            re.search("ALTER TABLE .* MODIFY .* (?!NULL);?$", statement.raw_sql)
        )


class MySqlAnalyser(BaseAnalyser):
    dialect = "mysql"

    specific_migration_checks: ClassVar[list[Check]] = [
        MySqlAlterColumnCheck(),
    ]

    @staticmethod
    def detect_column(sql: list[str] | str) -> str | None:
        if isinstance(sql, str):
            regex_result = re.search("COLUMN [`\"'](.*?)[`\"']", sql, re.IGNORECASE)
            if regex_result:
                return regex_result.group(1)
            regex_result = re.search("MODIFY [`\"'](.*?)[`\"']", sql, re.IGNORECASE)
            if regex_result:
                return regex_result.group(1)
        return None
