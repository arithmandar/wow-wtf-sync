# WoW WTF Backup

A Python/Tkinter desktop app for copying selected World of Warcraft addon
SavedVariables between a game installation and a local OneDrive sync folder.
It works on Windows and macOS; it does not connect to OneDrive itself.

## Setup

1. Install Python 3 with Tkinter. On macOS, use a Python distribution that
   includes Tkinter (for example, the installer from python.org). On Windows,
   enable **tcl/tk and IDLE** in the Python installer if Tkinter is missing.
2. Ensure OneDrive is running and create a `WoW-WTF` folder inside its local
   sync folder. Wait for OneDrive to finish syncing before using the app.
3. Run `python wow_wtf_sync.py` (on macOS, `python3 wow_wtf_sync.py`).
4. Check the game and backup paths in the app and use Browse to change them.
   Defaults are `C:\Games\World of Warcraft` and `~/OneDrive/WoW-WTF` on
   Windows, and `/Applications/World of Warcraft` and
   `~/Library/CloudStorage/OneDrive-Personal/WoW-WTF` on macOS. OneDrive
   folder names vary; select the actual local folder if necessary.
5. Click **Scan addons**, select the `.lua` filenames to include, and click
   **Apply and save**. Select game clients by clicking their names, then click
   **Save settings**. Scanning finds client folders and addon files in both
   the local game and backup folders, including character-specific settings.

Settings are stored separately on each computer in `~/.wow-wtf-sync.json`.
Repeat setup and selection on the other computer; use the same synced
`WoW-WTF` folder and make sure its contents are available locally.

## Everyday use

1. Close WoW completely so it has finished writing its settings.
2. On the source computer, click **Backup to OneDrive** and confirm.
3. Let OneDrive finish uploading, then let it finish downloading on the other
   computer. On-demand files must be available locally.
4. On the destination computer, click **Restore from OneDrive** and confirm
   before launching WoW.

The app copies all selected filenames in `SavedVariables` folders under
`WTF/Account`, for each selected client and account, preserving their paths.
Backup files are stored as `<backup>/<client>/WTF/Account/...`. Both
account-wide and realm/character settings are included. Client, account, realm,
character, and filename names must match for WoW to use restored files.

Copies overwrite existing destination files **regardless of modification time**;
there is no automatic conflict resolution, version history, deletion propagation,
or two-way merge. Review the confirmation before copying. Use OneDrive's version
history or another backup for recovery. `.lua.bak` files and non-addon WTF
files are not included. Symbolic links inside client account folders are not
followed. Missing client source folders and copy errors are reported.

## Tests

The tests are not needed to run the app. To run them from the project folder,
use `python -m unittest -v` (on macOS, `python3 -m unittest -v`).
