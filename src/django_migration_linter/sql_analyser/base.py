from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

from sqlglot import exp

from .parser import Statement, parse_statements

logger = logging.getLogger("django_migration_linter")


class CheckType(Enum):
    ERROR = 1
    WARNING = 2


class Check(ABC):
    code: ClassVar[str]
    message: ClassVar[str]
    type: ClassVar[CheckType] = CheckType.ERROR


class StatementCheck(Check):
    @abstractmethod
    def check(self, statement: Statement) -> bool:
        pass


class TransactionCheck(Check):
    @abstractmethod
    def check(self, statements: list[Statement]) -> bool:
        pass


class SqlParseErrorCheck(StatementCheck):
    code = "SQL_PARSE_ERROR"
    message = "SQL could not be parsed"

    def check(self, statement: Statement) -> bool:
        return statement.tree is None


class RenameTableCheck(StatementCheck):
    code = "RENAME_TABLE"
    message = "RENAMING tables"

    def check(self, statement: Statement) -> bool:
        if statement.alter_actions(exp.AlterRename):
            return True
        tree = statement.tree
        return (
            isinstance(tree, exp.Command)
            and tree.this.upper() == "RENAME"
            and tree.expression is not None
            and tree.expression.name.lstrip().upper().startswith("TABLE ")
        )


class NotNullCheck(TransactionCheck):
    code = "NOT_NULL"
    message = "NOT NULL constraint on columns"

    def check(self, statements: list[Statement]) -> bool:
        not_null: set[tuple[str | None, str]] = set()
        defaulted: set[tuple[str | None, str]] = set()

        for statement in statements:
            for action in statement.alter_actions(
                exp.ColumnDef, exp.ModifyColumn, exp.AlterColumn
            ):
                key = (statement.table, action.this.name)
                if isinstance(action, (exp.ColumnDef, exp.ModifyColumn)):
                    col_def = (
                        action if isinstance(action, exp.ColumnDef) else action.this
                    )
                    not_null_constraint = col_def.find(exp.NotNullColumnConstraint)
                    if (
                        not_null_constraint is not None
                        and not not_null_constraint.args.get("allow_null")
                    ):
                        not_null.add(key)
                    default_constraint = col_def.find(exp.DefaultColumnConstraint)
                    if default_constraint is not None and not isinstance(
                        default_constraint.this.unnest(), exp.Null
                    ):
                        defaulted.add(key)
                elif isinstance(action, exp.AlterColumn):
                    if action.args.get("allow_null") is False:
                        not_null.add(key)
                    elif action.args.get("drop") and action.args.get("allow_null"):
                        not_null.discard(key)
                    default = action.args.get("default")
                    if default is not None:
                        if isinstance(default.unnest(), exp.Null):
                            defaulted.discard(key)
                        else:
                            defaulted.add(key)
                    elif (
                        action.args.get("drop")
                        and action.args.get("allow_null") is None
                    ):
                        defaulted.discard(key)

        return bool(not_null - defaulted)


class DropColumnCheck(StatementCheck):
    code = "DROP_COLUMN"
    message = "DROPPING columns"

    def check(self, statement: Statement) -> bool:
        return any(
            action.args.get("kind") == "COLUMN"
            for action in statement.alter_actions(exp.Drop)
        )


class DropTableCheck(StatementCheck):
    code = "DROP_TABLE"
    message = "DROPPING table"

    def check(self, statement: Statement) -> bool:
        return (
            isinstance(statement.tree, exp.Drop)
            and statement.tree.args.get("kind") == "TABLE"
        )


class RenameColumnCheck(StatementCheck):
    code = "RENAME_COLUMN"
    message = "RENAMING columns"

    def check(self, statement: Statement) -> bool:
        if statement.alter_actions(exp.RenameColumn):
            return True
        return any(
            (rename_from := action.args.get("rename_from")) is not None
            and rename_from.name != action.this.name
            for action in statement.alter_actions(exp.ModifyColumn)
        )


class AlterColumnCheck(StatementCheck):
    code = "ALTER_COLUMN"
    message = (
        "ALTERING columns (Could be backward compatible. "
        "You may ignore this migration.)"
    )

    def check(self, statement: Statement) -> bool:
        return any(
            action.args.get("dtype") is not None
            for action in statement.alter_actions(exp.AlterColumn)
        )


class AddUniqueCheck(TransactionCheck):
    code = "ADD_UNIQUE"
    message = "ADDING unique constraint"

    def check(self, statements: list[Statement]) -> bool:
        created_tables = {
            statement.table
            for statement in statements
            if isinstance(statement.tree, exp.Create)
            and statement.tree.args.get("kind") == "TABLE"
            and statement.table is not None
        }
        for statement in statements:
            tree = statement.tree
            is_unique_index = (
                isinstance(tree, exp.Create)
                and tree.args.get("kind") == "INDEX"
                and bool(tree.args.get("unique"))
            )
            has_unique_constraint = any(
                action.find(exp.UniqueColumnConstraint) is not None
                for action in statement.alter_actions(exp.AddConstraint, exp.ColumnDef)
            )
            if (is_unique_index or has_unique_constraint) and (
                statement.table not in created_tables
            ):
                return True
        return False


@dataclass
class Issue:
    code: str
    message: str
    table: str | None = None
    column: str | None = None


class BaseAnalyser:
    dialect: ClassVar[str | None] = None

    base_migration_checks: ClassVar[list[Check]] = [
        SqlParseErrorCheck(),
        RenameTableCheck(),
        NotNullCheck(),
        DropColumnCheck(),
        DropTableCheck(),
        RenameColumnCheck(),
        AlterColumnCheck(),
        AddUniqueCheck(),
    ]

    specific_migration_checks: ClassVar[list[Check]] = []

    def __init__(self, exclude_migration_tests: Iterable[str] | None):
        self.exclude_migration_tests: Iterable[str] = exclude_migration_tests or []
        self.errors: list[Issue] = []
        self.warnings: list[Issue] = []
        self.ignored: list[Issue] = []
        checks_by_code = {c.code: c for c in self.base_migration_checks}
        checks_by_code.update({c.code: c for c in self.specific_migration_checks})
        self.migration_checks = list(checks_by_code.values())

    def analyse(self, sql_statements: list[str]) -> None:
        statements = parse_statements(sql_statements, dialect=self.dialect)

        for statement in statements:
            for statement_check in self.statement_checks:
                result = statement_check.check(statement)
                self._record_result(statement_check, result, statement.sql)

        raw_statements = [s.sql for s in statements]
        for transaction_check in self.transaction_checks:
            result = transaction_check.check(statements)
            self._record_result(transaction_check, result, raw_statements)

    @property
    def statement_checks(self) -> Iterable[StatementCheck]:
        return (c for c in self.migration_checks if isinstance(c, StatementCheck))

    @property
    def transaction_checks(self) -> Iterable[TransactionCheck]:
        return (c for c in self.migration_checks if isinstance(c, TransactionCheck))

    def _record_result(self, check: Check, matched: bool, sql: list[str] | str) -> None:
        if matched:
            if check.code in self.exclude_migration_tests:
                action = "IGNORED"
                list_to_add = self.ignored
            elif check.type == CheckType.WARNING:
                action = "WARNING"
                list_to_add = self.warnings
            else:
                action = "ERROR"
                list_to_add = self.errors
            logger.debug("Testing %s -- %s", sql, action)
            issue = self.build_issue(migration_check=check, sql_statement=sql)
            list_to_add.append(issue)
        else:
            logger.debug("Testing %s -- PASSED", sql)

    def build_issue(
        self, migration_check: Check, sql_statement: list[str] | str
    ) -> Issue:
        table = self.detect_table(sql_statement)
        col = self.detect_column(sql_statement)
        return Issue(
            code=migration_check.code,
            message=migration_check.message,
            table=table,
            column=col,
        )

    @staticmethod
    def detect_table(sql: list[str] | str) -> str | None:
        if isinstance(sql, str):
            regex_result = re.search("TABLE [`\"'](.*?)[`\"']", sql, re.IGNORECASE)
            if regex_result:
                return regex_result.group(1)
        return None

    @staticmethod
    def detect_column(sql: list[str] | str) -> str | None:
        if isinstance(sql, str):
            regex_result = re.search("COLUMN [`\"'](.*?)[`\"']", sql, re.IGNORECASE)
            if regex_result:
                return regex_result.group(1)
        return None
