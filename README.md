# WoW WTF Backup

A Python/Tkinter desktop app for copying selected World of Warcraft addon
SavedVariables between a game installation and a local cloud-drive sync folder.
It works on Windows and macOS and supports OneDrive, Dropbox, Google Drive, and
custom local sync folders; it does not connect to cloud services directly.

## Setup

1. Install Python 3 with Tkinter. On macOS, use a Python distribution that
   includes Tkinter (for example, the installer from python.org). On Windows,
   enable **tcl/tk and IDLE** in the Python installer if Tkinter is missing.
2. Ensure your cloud-drive app is running and its local sync folder is available.
3. Run `python wow_wtf_sync.py` (on macOS, `python3 wow_wtf_sync.py`).
4. Choose a cloud drive from the dropdown. The app fills in a common local
   folder path; paths can vary by account or setup, so edit it or use Browse
   when needed. The backup folder is named `WoW-WTF`; the app creates it when
   its parent sync folder exists, but does not create a missing cloud-drive
   folder. The path status indicates whether the folder is ready or its parent
   is missing.
5. Check the game folder, then click **Scan addons**, select the `.lua`
   filenames to include, and click
   **Apply and save**. Select game clients by clicking their names, then click
   **Save settings**. Scanning finds client folders and addon files in both
   the local game and cloud-drive backup folders, including character-specific
   settings.

Settings are stored separately on each computer in `~/.wow-wtf-sync.json`.
Repeat setup and selection on the other computer; select the same synced
`WoW-WTF` folder and make sure its contents are available locally.
Choose **Dark** or **Light** in the Theme dropdown; the change applies
immediately. Click **Save settings** to remember it on that computer.

## Everyday use

1. Close WoW completely so it has finished writing its settings.
2. On the source computer, click **Backup to cloud drive** and confirm.
3. Let your cloud-drive service finish syncing, then let it finish syncing on
   the other computer. On-demand files must be available locally.
4. On the destination computer, click **Restore from cloud drive** and confirm
   before launching WoW.

## Versioning and revision history

The current version is **1.1.0**. The app uses Semantic Versioning. Its version
appears in the window title; run `python wow_wtf_sync.py --version` to print it
(on macOS, use `python3`). When preparing a release, update `__version__` in
`wow_wtf_sync.py` and add a dated entry to [CHANGELOG.md](CHANGELOG.md).
After merging those changes, push a tag such as `v1.1.0` pointing to the release
commit that includes the release workflow. GitHub Actions creates a GitHub
Release using the matching changelog entry from that tag. The workflow fails if
the entry is missing or empty; tags with a semantic-version prerelease suffix
create prereleases. Existing tags do not trigger the workflow retroactively.
Push tags using Git credentials: tags pushed by a workflow using `GITHUB_TOKEN`
do not trigger another workflow.

The app copies all selected filenames in `SavedVariables` folders under
`WTF/Account`, for each selected client and account, preserving their paths.
Backup files are stored as `<backup>/<client>/WTF/Account/...`. Both
account-wide and realm/character settings are included. Client, account, realm,
character, and filename names must match for WoW to use restored files.

Copies overwrite existing destination files **regardless of modification time**;
there is no automatic conflict resolution, version history, deletion propagation,
or two-way merge. Review the confirmation before copying. Use your cloud
provider's version history or another backup for recovery. `.lua.bak` files
and non-addon WTF files are not included. Symbolic links inside client account
folders are not followed. Missing client source folders and copy errors are
reported.

## Tests

The tests are not needed to run the app. To run them from the project folder,
use `python -m unittest -v` (on macOS, `python3 -m unittest -v`).

## License

This project is licensed under the [MIT License](LICENSE).
