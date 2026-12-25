from __future__ import annotations

import re
from typing import ClassVar

from sqlglot import exp

from .base import (
    BaseAnalyser,
    Check,
    DropTableCheck,
    NotNullCheck,
    RenameTableCheck,
    TransactionCheck,
)
from .parser import Statement


def _get_rebuild_rename(statement: Statement) -> tuple[str, str] | None:
    if statement.table is None:
        return None
    for action in statement.alter_actions(exp.AlterRename):
        target = action.this.name
        if statement.table.startswith("new__") or target.endswith("__old"):
            return (statement.table, target)
    return None


class SqliteRenameTableCheck(RenameTableCheck):
    def check(self, statement: Statement) -> bool:
        if not super().check(statement):
            return False
        return _get_rebuild_rename(statement) is None


class SqliteDropTableCheck(TransactionCheck):
    code = DropTableCheck.code
    message = DropTableCheck.message

    def check(self, statements: list[Statement]) -> bool:
        created_tables = {
            statement.table
            for statement in statements
            if isinstance(statement.tree, exp.Create)
            and statement.tree.args.get("kind") == "TABLE"
            and statement.table is not None
        }
        rebuilt_dropped_tables: set[str] = set()
        for statement in statements:
            rename = _get_rebuild_rename(statement)
            if rename is None:
                continue
            src, dst = rename
            if src in created_tables:
                rebuilt_dropped_tables.add(dst)

        for statement in statements:
            if (
                isinstance(statement.tree, exp.Drop)
                and statement.tree.args.get("kind") == "TABLE"
                and statement.table not in rebuilt_dropped_tables
            ):
                return True
        return False


class SqliteNotNullCheck(NotNullCheck):
    def check(self, statements: list[Statement]) -> bool:
        if super().check(statements):
            return True

        rebuilt_create_tables: set[str] = set()
        for statement in statements:
            rename = _get_rebuild_rename(statement)
            if rename is not None:
                rebuilt_create_tables.add(rename[0])

        for statement in statements:
            if (
                isinstance(statement.tree, exp.Create)
                and statement.tree.args.get("kind") == "TABLE"
                and statement.table in rebuilt_create_tables
            ):
                for col in statement.tree.find_all(exp.ColumnDef):
                    if col.find(exp.PrimaryKeyColumnConstraint) is not None:
                        continue
                    not_null = col.find(exp.NotNullColumnConstraint)
                    if not_null is None or not_null.args.get("allow_null"):
                        continue
                    default = col.find(exp.DefaultColumnConstraint)
                    if default is None or isinstance(default.this.unnest(), exp.Null):
                        return True
        return False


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
