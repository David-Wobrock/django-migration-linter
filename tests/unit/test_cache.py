from __future__ import annotations

import tempfile
import unittest

from django_migration_linter.cache import Cache


class CacheLoadTestCase(unittest.TestCase):
    def test_load_ignores_corrupted_cache_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = Cache(tmpdir, "default", tmpdir, {})
            with open(cache.filename, "wb") as f:
                f.write(b"not a pickle")

            loaded_cache = Cache(tmpdir, "default", tmpdir, {})
            loaded_cache.load()

            self.assertEqual({}, dict(loaded_cache))

    def test_load_ignores_empty_cache_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = Cache(tmpdir, "default", tmpdir, {})
            with open(cache.filename, "wb"):
                pass

            loaded_cache = Cache(tmpdir, "default", tmpdir, {})
            loaded_cache.load()

            self.assertEqual({}, dict(loaded_cache))