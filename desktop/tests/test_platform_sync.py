import json
import tempfile
import unittest
from pathlib import Path

from recommendica_desktop.platform_sync import SyncCache


class SyncCacheTests(unittest.TestCase):
    def test_applies_changes_and_retains_conflicts(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = SyncCache(path=Path(directory) / "cache.json")
            result = cache.apply_pull(
                "project-1",
                {
                    "server_time": "2026-12-11T00:00:00Z",
                    "changes": [
                        {
                            "entity_type": "note",
                            "entity_id": "note-1",
                            "operation": "upsert",
                            "status": "applied",
                            "server_version": 2,
                            "payload": {"title": "Reading note", "content": "Private"},
                        },
                        {
                            "entity_type": "note",
                            "entity_id": "note-2",
                            "operation": "upsert",
                            "status": "conflict",
                            "server_version": 3,
                            "conflict": {"reason": "stale_base_version"},
                        },
                    ],
                },
            )
            self.assertEqual(result["applied"], 1)
            self.assertEqual(result["conflicts"], 1)
            saved = json.loads((Path(directory) / "cache.json").read_text())
            note = saved["projects"]["project-1"]["entities"]["note:note-1"]
            self.assertEqual(note["payload"]["title"], "Reading note")
            self.assertEqual(note["server_version"], 2)
            self.assertEqual(saved["conflicts"][0]["entity_id"], "note-2")
            self.assertEqual(
                saved["projects"]["project-1"]["cursor"], "2026-12-11T00:00:00Z"
            )

    def test_missing_cache_starts_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = SyncCache(path=Path(directory) / "missing.json")
            data = cache.load()
            self.assertEqual(data["projects"], {})
            self.assertEqual(data["conflicts"], [])

    def test_deletion_is_an_operation_not_a_local_delete(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = SyncCache(path=Path(directory) / "cache.json")
            cache.apply_pull(
                "project-1",
                {
                    "server_time": "now",
                    "changes": [
                        {
                            "entity_type": "note",
                            "entity_id": "note-1",
                            "operation": "delete",
                            "status": "applied",
                            "server_version": 2,
                            "payload": {},
                        }
                    ],
                },
            )
            entity = cache.data["projects"]["project-1"]["entities"]["note:note-1"]
            self.assertEqual(entity["operation"], "delete")
            # The cache records the operation; it does not delete anything else.
            self.assertIn("note:note-1", cache.data["projects"]["project-1"]["entities"])


if __name__ == "__main__":
    unittest.main()