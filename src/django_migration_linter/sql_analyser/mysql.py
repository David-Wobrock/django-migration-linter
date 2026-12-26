from __future__ import annotations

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
