from __future__ import annotations

import hashlib
import json
import os
import pickle


class Cache(dict):
    def __init__(
        self,
        django_folder: str | None,
        database: str,
        cache_path: str,
        caching_options: dict[str, str],
    ):
        options_hash = hashlib.md5(
            json.dumps(caching_options, sort_keys=True).encode("utf-8"),
            usedforsecurity=False,
        ).hexdigest()
        self.filename = os.path.join(
            cache_path,
            "{}_{}_{}.pickle".format(
                str(django_folder).replace(os.sep, "_"), database, options_hash
            ),
        )

        if not os.path.exists(os.path.dirname(self.filename)):
            os.makedirs(os.path.dirname(self.filename))

        super().__init__()

    def load(self) -> None:
        try:
            with open(self.filename, "rb") as f:
                tmp_dict = pickle.load(f)
                self.update(tmp_dict)
        except (OSError, pickle.UnpicklingError, EOFError):
            pass

    def save(self) -> None:
        with open(self.filename, "wb") as f:
            pickle.dump(self, f, protocol=2)
