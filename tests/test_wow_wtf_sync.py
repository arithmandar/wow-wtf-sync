import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest import mock

import wow_wtf_sync as sync


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.game = self.root / "game"
        self.backup = self.root / "backup"
        self.game.mkdir()
        self.backup.mkdir()

    def write(self, root, client, relative, contents):
        path = root / client / "WTF" / "Account" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")
        return path

    def test_scan_and_copy_selected_files_across_accounts_and_characters(self):
        account = "ARITH-1/SavedVariables/Accountant_Classic.lua"
        character = "ARITH-1/Realm/Character/SavedVariables/Accountant_Classic.lua"
        self.write(self.game, "_retail_", account, "retail account")
        self.write(self.game, "_retail_", character, "retail character")
        self.write(self.game, "_retail_", "ARITH-1/SavedVariables/Other.lua", "other")
        self.write(self.game, "_retail_", "ARITH-1/SavedVariables/Other.lua.bak", "backup")
        self.write(self.game, "_forever_", account, "forever account")
        self.write(self.backup, "_classic_", "A/SavedVariables/Remote.lua", "remote")

        clients = sync.discover_clients(self.game, self.backup)
        self.assertIn("_forever_", clients)
        self.assertEqual(sync.scan(self.game, self.backup, clients),
                         ["Accountant_Classic.lua", "Other.lua", "Remote.lua"])
        plan, missing = sync.make_plan(self.game, self.backup, ["_retail_"], ["Accountant_Classic.lua"])
        self.assertEqual(missing, [])
        self.assertEqual(sync.copy_plan(plan), (2, []))
        self.assertEqual((self.backup / "_retail_" / "WTF" / "Account" / account).read_text(), "retail account")
        self.assertEqual((self.backup / "_retail_" / "WTF" / "Account" / character).read_text(), "retail character")
        self.assertFalse((self.backup / "_forever_").exists())

    def test_restore_overwrites_and_reports_missing_client(self):
        relative = "A/SavedVariables/Addon.lua"
        self.write(self.backup, "_forever_", relative, "from backup")
        target = self.write(self.game, "_forever_", relative, "local")
        plan, missing = sync.make_plan(self.backup, self.game, ["_forever_", "_retail_"], ["Addon.lua"])
        self.assertEqual(missing, ["_retail_"])
        self.assertEqual(sync.copy_plan(plan), (1, []))
        self.assertEqual(target.read_text(), "from backup")

    def test_copy_failure_preserves_existing_file_and_reports_error(self):
        relative = "A/SavedVariables/Addon.lua"
        source = self.write(self.game, "_retail_", relative, "new")
        target = self.write(self.backup, "_retail_", relative, "old")
        with mock.patch.object(sync.shutil, "copy2", side_effect=OSError("copy failed")):
            copied, errors = sync.copy_plan([(source, target)])
        self.assertEqual(copied, 0)
        self.assertIn("copy failed", errors[0])
        self.assertEqual(target.read_text(), "old")
        self.assertEqual(list(target.parent.glob(".wow-wtf-*")), [])

    def test_requires_existing_separate_roots_and_valid_selection(self):
        with self.assertRaisesRegex(ValueError, "non-overlapping"):
            sync.roots(str(self.game), str(self.game / "nested"))
        with self.assertRaisesRegex(ValueError, "does not exist"):
            sync.roots(str(self.game), str(self.root / "missing"))
        with self.assertRaisesRegex(ValueError, "game client"):
            sync.make_plan(self.game, self.backup, [], ["Addon.lua"])
        with self.assertRaisesRegex(ValueError, "Invalid client"):
            sync.make_plan(self.game, self.backup, ["../evil"], ["Addon.lua"])

    def test_symlink_destination_is_rejected(self):
        relative = "A/SavedVariables/Addon.lua"
        self.write(self.game, "_retail_", relative, "source")
        link = self.backup / "_retail_"
        try:
            link.symlink_to(self.game / "_retail_", target_is_directory=True)
        except OSError:
            link_check = mock.patch.object(Path, "is_symlink", autospec=True, side_effect=lambda path: path == link)
        else:
            link_check = nullcontext()
        with link_check:
            with self.assertRaisesRegex(ValueError, "symbolic link"):
                sync.make_plan(self.game, self.backup, ["_retail_"], ["Addon.lua"])

    def test_config_persists_paths_clients_and_addons(self):
        config_path = self.root / "settings.json"
        config = {"game": str(self.game), "backup": str(self.backup),
                  "clients": ["_forever_"], "addons": ["Addon.lua"]}
        with mock.patch.object(sync, "CONFIG_PATH", config_path), mock.patch.object(sync.platform, "system", return_value="Darwin"):
            sync.save_config(config)
            self.assertEqual(sync.load_config(), config)

    def test_platform_defaults(self):
        with mock.patch.object(sync.platform, "system", return_value="Windows"):
            self.assertEqual(sync.defaults()["game"], r"C:\Games\World of Warcraft")
        with mock.patch.object(sync.platform, "system", return_value="Darwin"):
            self.assertEqual(sync.defaults()["game"], "/Applications/World of Warcraft")


if __name__ == "__main__":
    unittest.main()
