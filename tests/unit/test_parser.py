from __future__ import annotations

import unittest

from django_migration_linter.sql_analyser.parser import split_sql


class ParserTestCase(unittest.TestCase):
    def test_split_sql(self):
        sql = """
        -- A comment
        SELECT
         1;
         SELECT 3;
        DROP TABLE
        'field';
        """
        actual = split_sql(sql)
        expected = ["SELECT\n         1;", "SELECT 3;", "DROP TABLE\n        'field';"]
        self.assertEqual(actual, expected)

    def test_split_sql_empty_statements(self):
        self.assertEqual(split_sql("SELECT 1; ; COMMIT;"), ["SELECT 1;", "COMMIT;"])
        self.assertEqual(split_sql("SELECT 1;;"), ["SELECT 1;"])
        self.assertEqual(split_sql(";"), [])
        self.assertEqual(split_sql("-- comment;\n;"), [])
