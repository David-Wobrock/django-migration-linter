from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

from .parser import split_sql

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
    def check(self, sql: str) -> bool:
        pass


class TransactionCheck(Check):
    @abstractmethod
    def check(self, sql_statements: list[str]) -> bool:
        pass


class RenameTableCheck(StatementCheck):
    code = "RENAME_TABLE"
    message = "RENAMING tables"

    def check(self, sql: str) -> bool:
        return bool(
            re.search("RENAME TABLE", sql) or re.search("ALTER TABLE .* RENAME TO", sql)
        )


class NotNullCheck(TransactionCheck):
    code = "NOT_NULL"
    message = "NOT NULL constraint on columns"

    def check(self, sql_statements: list[str]) -> bool:
        # TODO: improve to detect that the same column is concerned
        not_null_column = False
        has_default_value = False

        for sql in sql_statements:
            if re.search("(?<!DROP )(?<!IS )NOT NULL", sql) and not (
                sql.startswith(("CREATE TABLE", "CREATE INDEX", "CREATE UNIQUE INDEX"))
            ):
                not_null_column = True
            if re.search("DEFAULT (?!NULL).*NOT NULL", sql):
                has_default_value = True
            if "SET DEFAULT" in sql and "SET DEFAULT NULL" not in sql:
                has_default_value = True
            if "DROP DEFAULT" in sql:
                has_default_value = False

        return not_null_column and not has_default_value


class DropColumnCheck(StatementCheck):
    code = "DROP_COLUMN"
    message = "DROPPING columns"

    def check(self, sql: str) -> bool:
        return bool(re.search("DROP COLUMN", sql))


class DropTableCheck(StatementCheck):
    code = "DROP_TABLE"
    message = "DROPPING table"

    def check(self, sql: str) -> bool:
        return sql.startswith("DROP TABLE")


class RenameColumnCheck(StatementCheck):
    code = "RENAME_COLUMN"
    message = "RENAMING columns"

    def check(self, sql: str) -> bool:
        return bool(
            re.search("ALTER TABLE .* CHANGE", sql)
            or re.search("ALTER TABLE .* RENAME COLUMN", sql)
        )


class AlterColumnCheck(StatementCheck):
    code = "ALTER_COLUMN"
    message = (
        "ALTERING columns (Could be backward compatible. "
        "You may ignore this migration.)"
    )

    def check(self, sql: str) -> bool:
        return bool(re.search("ALTER TABLE .* ALTER COLUMN .* TYPE", sql))


class AddUniqueCheck(TransactionCheck):
    code = "ADD_UNIQUE"
    message = "ADDING unique constraint"

    def check(self, sql_statements: list[str]) -> bool:
        regex_result = None
        for sql in sql_statements:
            regex_result = re.search(
                "ALTER TABLE (.*) ADD CONSTRAINT .* UNIQUE", sql
            ) or re.search('CREATE UNIQUE INDEX .* ON (".*?")', sql)
            if regex_result:
                break
        if not regex_result:
            return False

        concerned_table = regex_result.group(1)
        table_is_added_in_transaction = any(
            sql.startswith(f"CREATE TABLE {concerned_table}") for sql in sql_statements
        )
        return not table_is_added_in_transaction


@dataclass
class Issue:
    code: str
    message: str
    table: str | None = None
    column: str | None = None


class BaseAnalyser:
    base_migration_checks: ClassVar[list[Check]] = [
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
        statements = [stmt for raw in sql_statements for stmt in split_sql(raw)]

        for statement in statements:
            for statement_check in self.statement_checks:
                result = statement_check.check(statement)
                self._record_result(statement_check, result, statement)

        for transaction_check in self.transaction_checks:
            result = transaction_check.check(statements)
            self._record_result(transaction_check, result, statements)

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
