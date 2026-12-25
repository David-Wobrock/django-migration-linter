from __future__ import annotations

from typing import ClassVar

from sqlglot import exp

from .base import BaseAnalyser, Check, CheckType, StatementCheck, TransactionCheck
from .parser import Statement


def has_create_index(
    statements: list[Statement], ignore_concurrently: bool = True
) -> bool:
    created_tables: set[str] = set()
    for statement in statements:
        tree = statement.tree
        if not isinstance(tree, exp.Create):
            continue
        kind = tree.args.get("kind")
        if kind == "TABLE" and statement.table is not None:
            created_tables.add(statement.table)
        elif kind == "INDEX":
            if ignore_concurrently and tree.args.get("concurrently"):
                continue
            if statement.table not in created_tables:
                return True
    return False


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
        if not (statements and isinstance(statements[0].tree, exp.Transaction)):
            return False

        # Nearly every `ALTER TABLE` acquires an exclusive lock.
        if any(
            isinstance(s.tree, exp.Alter) and s.tree.args.get("kind") == "TABLE"
            for s in statements
        ):
            return has_create_index(statements, ignore_concurrently=False)
        return False


class PostgresqlDropIndexCheck(StatementCheck):
    code = "DROP_INDEX"
    message = "DROP INDEX locks table"
    type = CheckType.WARNING

    def check(self, statement: Statement) -> bool:
        tree = statement.tree
        return (
            isinstance(tree, exp.Drop)
            and tree.args.get("kind") == "INDEX"
            and not tree.args.get("concurrently")
        )


class PostgresqlReindexCheck(StatementCheck):
    code = "REINDEX"
    message = "REINDEX locks table"
    type = CheckType.WARNING

    def check(self, statement: Statement) -> bool:
        tree = statement.tree
        if not (isinstance(tree, exp.Command) and tree.this.upper() == "REINDEX"):
            return False
        expression = tree.expression.name.upper() if tree.expression else ""
        return "CONCURRENTLY" not in expression.split()


class PostgresqlAnalyser(BaseAnalyser):
    dialect = "postgres"

    specific_migration_checks: ClassVar[list[Check]] = [
        PostgresqlCreateIndexCheck(),
        PostgresqlCreateIndexExclusiveCheck(),
        PostgresqlDropIndexCheck(),
        PostgresqlReindexCheck(),
    ]
