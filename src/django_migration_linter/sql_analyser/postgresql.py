from __future__ import annotations

import re
from typing import ClassVar

from .base import BaseAnalyser, Check, CheckType, StatementCheck, TransactionCheck
from .parser import Statement


def has_create_index(
    statements: list[Statement], ignore_concurrently: bool = True
) -> bool:
    regex_result = None
    for i, statement in enumerate(statements):
        sql = statement.raw_sql
        regex_result = re.search(r"CREATE (UNIQUE )?INDEX.*ON (.*) \(", sql)
        if ignore_concurrently and re.search("INDEX CONCURRENTLY", sql):
            regex_result = None
        if regex_result:
            break
    if not regex_result:
        return False

    preceding_statements = statements[:i]
    concerned_table = regex_result.group(2)
    table_is_added_in_transaction = any(
        s.raw_sql.startswith(f"CREATE TABLE {concerned_table}")
        for s in preceding_statements
    )
    return not table_is_added_in_transaction


class PostgresqlCreateIndexCheck(TransactionCheck):
    code = "CREATE_INDEX"
    message = "CREATE INDEX locks table"
    type = CheckType.WARNING

    def check(self, statements: list[Statement]) -> bool:
        return has_create_index(statements)


class PostgresqlCreateIndexExclusiveCheck(TransactionCheck):
    code = "CREATE_INDEX_EXCLUSIVE"
    message = "CREATE INDEX prolongs transaction, delaying lock release"
    type = CheckType.WARNING

    def check(self, statements: list[Statement]) -> bool:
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
        if not (statements and statements[0].raw_sql.startswith("BEGIN")):
            return False

        for statement in statements:
            # Nearly every `ALTER TABLE` acquires an exclusive lock.
            if statement.raw_sql.startswith("ALTER TABLE"):
                return has_create_index(statements, ignore_concurrently=False)
        return False


class PostgresqlDropIndexCheck(StatementCheck):
    code = "DROP_INDEX"
    message = "DROP INDEX locks table"
    type = CheckType.WARNING

    def check(self, statement: Statement) -> bool:
        return bool(
            re.search("DROP INDEX", statement.raw_sql)
            and not re.search("INDEX CONCURRENTLY", statement.raw_sql)
        )


class PostgresqlReindexCheck(StatementCheck):
    code = "REINDEX"
    message = "REINDEX locks table"
    type = CheckType.WARNING

    def check(self, statement: Statement) -> bool:
        return statement.raw_sql.startswith("REINDEX")


class PostgresqlAnalyser(BaseAnalyser):
    dialect = "postgres"

    specific_migration_checks: ClassVar[list[Check]] = [
        PostgresqlCreateIndexCheck(),
        PostgresqlCreateIndexExclusiveCheck(),
        PostgresqlDropIndexCheck(),
        PostgresqlReindexCheck(),
    ]
