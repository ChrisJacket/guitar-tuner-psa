"""
guitar_tuner/storage/json_store.py
==================================
Safe JSON file access: corrupt files are backed up instead of overwritten and writes are atomic.
"""
import json
import logging
import os
import tempfile
import time
from typing import Any, Optional

log = logging.getLogger(__name__)


class JsonFile:
    def __init__(self, path: str):
        self.path = path

    def load(self) -> Optional[Any]:
        """
        Return the parsed content, or None if the file is missing or unreadable.
        An unparsable file is renamed to '<name>.corrupt-<timestamp>' so a later save cannot destroy it.
        """
        if not os.path.exists(self.path):
            return None
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError) as e:
            log.error("Could not read %s: %s", self.path, e)
            self._backup_corrupt()
            return None

    def _backup_corrupt(self) -> None:
        backup = f"{self.path}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"
        try:
            os.replace(self.path, backup)
            log.warning("Moved unreadable file to %s", backup)
        except OSError as e:
            log.error("Could not back up %s: %s", self.path, e)

    def save(self, data: Any) -> bool:
        """Write via a temporary file + atomic rename, so a crash never leaves a half-written file."""
        directory = os.path.dirname(os.path.abspath(self.path))
        try:
            fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=directory)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=4)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp_path, self.path)
            except BaseException:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                raise
            return True
        except OSError as e:
            log.error("Could not save %s: %s", self.path, e)
            return False
