import tempfile
import unittest
from contextlib import nullcontext, redirect_stdout
from io import StringIO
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
        config = {"game": str(self.game), "cloud_service": "Dropbox", "theme": "Light", "backup": str(self.backup),
                  "clients": ["_forever_"], "addons": ["Addon.lua"]}
        with mock.patch.object(sync, "CONFIG_PATH", config_path), mock.patch.object(sync.platform, "system", return_value="Darwin"):
            sync.save_config(config)
            self.assertEqual(sync.load_config(), config)
            legacy_config = {key: value for key, value in config.items() if key not in ("cloud_service", "theme")}
            sync.save_config(legacy_config)
            loaded = sync.load_config()
            self.assertEqual(loaded["backup"], config["backup"])
            self.assertEqual(loaded["cloud_service"], "OneDrive")
            self.assertEqual(loaded["theme"], "Dark")
            legacy_config["theme"] = "Unknown"
            sync.save_config(legacy_config)
            with self.assertRaisesRegex(ValueError, "theme"):
                sync.load_config()

    def test_cloud_drive_defaults_and_backup_folder_creation(self):
        with mock.patch.object(sync.Path, "home", return_value=self.root):
            self.assertEqual(
                sync.default_backup_path("Dropbox", "Windows"),
                str(self.root / "Dropbox" / "WoW-WTF"),
            )
        cloud_root = self.root / "Dropbox"
        cloud_root.mkdir()
        backup = cloud_root / "WoW-WTF"
        self.assertEqual(sync.prepare_backup_folder(backup), "created")
        self.assertTrue(backup.is_dir())
        self.assertEqual(sync.prepare_backup_folder(backup), "exists")
        self.assertEqual(sync.prepare_backup_folder(self.root / "missing" / "WoW-WTF"), "parent_missing")
        existing_file = self.root / "not-a-folder"
        existing_file.write_text("data", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not a folder"):
            sync.prepare_backup_folder(existing_file)

    def test_platform_defaults(self):
        with mock.patch.object(sync.platform, "system", return_value="Windows"):
            self.assertEqual(sync.defaults()["game"], r"C:\Games\World of Warcraft")
        with mock.patch.object(sync.platform, "system", return_value="Darwin"):
            self.assertEqual(sync.defaults()["game"], "/Applications/World of Warcraft")

    def test_theme_switch_updates_widgets_and_addon_dialog(self):
        try:
            import tkinter as tk
            from tkinter import filedialog, messagebox, ttk
        except ImportError:
            self.skipTest("Tkinter is not installed")
        try:
            window = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk is unavailable: {error}")
        self.addCleanup(window.destroy)
        window.withdraw()
        config = {"game": str(self.game), "backup": str(self.backup), "cloud_service": "OneDrive",
                  "theme": "Dark", "clients": ["_retail_"], "addons": []}
        with mock.patch.multiple(sync, tk=tk, ttk=ttk, filedialog=filedialog, messagebox=messagebox, create=True):
            app = sync.App(window, config)
            dark_background = app.clients.cget("background")
            app.theme.set("Light")
            app.theme_changed()
            self.assertNotEqual(app.clients.cget("background"), dark_background)
            self.assertEqual(app.clients.cget("background"), app.addons.cget("background"))
            self.assertEqual(app.values()["clients"], ["_retail_"])
            self.assertEqual(app.values()["theme"], "Light")
            app.show_scan(["_retail_"], ["Addon.lua"], ["_retail_"])
            dialog = next(child for child in window.winfo_children() if isinstance(child, tk.Toplevel))
            self.assertEqual(dialog.cget("background"), window.cget("background"))
            listing = next(child for container in dialog.winfo_children()
                           for child in container.winfo_children() if isinstance(child, tk.Listbox))
            self.assertEqual(listing.cget("background"), app.clients.cget("background"))
            dialog.destroy()
            app.theme.set("Dark")
            app.theme_changed()
            self.assertEqual(app.clients.cget("background"), dark_background)

    def test_version_option_prints_version_without_starting_gui(self):
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as exit_info:
            sync.main(["--version"])
        self.assertEqual(exit_info.exception.code, 0)
        self.assertIn(sync.__version__, output.getvalue())


if __name__ == "__main__":
    unittest.main()
