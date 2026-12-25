from __future__ import annotations

import re
from typing import ClassVar

from .base import BaseAnalyser, Check, CheckType, StatementCheck, TransactionCheck


def has_create_index(
    sql_statements: list[str], ignore_concurrently: bool = True
) -> bool:
    regex_result = None
    for i, sql in enumerate(sql_statements):
        regex_result = re.search(r"CREATE (UNIQUE )?INDEX.*ON (.*) \(", sql)
        if ignore_concurrently and re.search("INDEX CONCURRENTLY", sql):
            regex_result = None
        if regex_result:
            break
    if not regex_result:
        return False

    preceding_sql_statements = sql_statements[:i]
    concerned_table = regex_result.group(2)
    table_is_added_in_transaction = any(
        sql.startswith(f"CREATE TABLE {concerned_table}")
        for sql in preceding_sql_statements
    )
    return not table_is_added_in_transaction


class PostgresqlCreateIndexCheck(TransactionCheck):
    code = "CREATE_INDEX"
    message = "CREATE INDEX locks table"
    type = CheckType.WARNING

    def check(self, sql_statements: list[str]) -> bool:
        return has_create_index(sql_statements)


class PostgresqlCreateIndexExclusiveCheck(TransactionCheck):
    code = "CREATE_INDEX_EXCLUSIVE"
    message = "CREATE INDEX prolongs transaction, delaying lock release"
    type = CheckType.WARNING

    def check(self, sql_statements: list[str]) -> bool:
        """Return if a migration opens a transaction, acquires EXCLUSIVE lock, then indexes.

        Any locks that are obtained after a transaction is opened will not be released
        until that transaction either commits or rolls back.

        Accordingly, it's extremely important that a migration avoid any long-running
        queries while exclusive locks are held.

        Building an index is generally a long-running operation. A standard index
        creation (that is, avoiding use of `CONCURRENTLY`) can be safe to run on
        tables which are small in size and/or read-heavy. (`CREATE INDEX` only
        prevents writes to a table; reads are allowed during index creation).

        This check is a stricter version of `CREATE_INDEX` -- if a team wishes
        to build indices nonconcurrently, it's imperative to be mindful of locks.
        """
        if not (sql_statements and sql_statements[0].startswith("BEGIN")):
            return False

        for sql in sql_statements:
            # Nearly every `ALTER TABLE` acquires an exclusive lock.
            if sql.startswith("ALTER TABLE"):
                return has_create_index(sql_statements, ignore_concurrently=False)
        return False


class PostgresqlDropIndexCheck(StatementCheck):
    code = "DROP_INDEX"
    message = "DROP INDEX locks table"
    type = CheckType.WARNING

    def check(self, sql: str) -> bool:
        return bool(
            re.search("DROP INDEX", sql) and not re.search("INDEX CONCURRENTLY", sql)
        )


class PostgresqlReindexCheck(StatementCheck):
    code = "REINDEX"
    message = "REINDEX locks table"
    type = CheckType.WARNING

    def check(self, sql: str) -> bool:
        return sql.startswith("REINDEX")


class PostgresqlAnalyser(BaseAnalyser):
    specific_migration_checks: ClassVar[list[Check]] = [
        PostgresqlCreateIndexCheck(),
        PostgresqlCreateIndexExclusiveCheck(),
        PostgresqlDropIndexCheck(),
        PostgresqlReindexCheck(),
    ]
