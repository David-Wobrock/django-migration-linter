from __future__ import annotations

import re
from typing import ClassVar

from sqlglot import exp

from .base import AlterColumnCheck, BaseAnalyser, Check
from .parser import Statement


class MySqlAlterColumnCheck(AlterColumnCheck):
    def check(self, statement: Statement) -> bool:
        return any(
            action.args.get("rename_from") is None
            and action.this.find(exp.NotNullColumnConstraint) is None
            for action in statement.alter_actions(exp.ModifyColumn)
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
