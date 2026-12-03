#!/usr/bin/env python3
"""Back up selected World of Warcraft addon settings to a local cloud-drive folder."""

import argparse
import json
import os
import platform
import queue
import shutil
import sys
import tempfile
import threading
from pathlib import Path


CONFIG_PATH = Path.home() / ".wow-wtf-sync.json"
DEFAULT_CLIENTS = ["_retail_", "_classic_", "_classic_era_", "_forever_"]
CLOUD_SERVICES = ("OneDrive", "Dropbox", "Google Drive", "Custom")
__version__ = "1.1.0"

THEMES = {
    "Dark": {
        "background": "#211b17", "field": "#151310", "text": "#f3e5c4",
        "accent": "#e5bd68", "selection": "#6b4c23", "selected_text": "#ffffff",
        "border": "#725933", "button": "#493824", "button_border": "#9c7a3a",
        "button_dark": "#392b1d", "button_active": "#5a4428",
        "active_text": "#ffffff", "disabled_text": "#a09277",
    },
    "Light": {
        "background": "#f5eddb", "field": "#fffaf0", "text": "#302419",
        "accent": "#79531c", "selection": "#765121", "selected_text": "#ffffff",
        "border": "#a88858", "button": "#e5d3b1", "button_border": "#9b7941",
        "button_dark": "#b69a70", "button_active": "#d2b88a",
        "active_text": "#302419", "disabled_text": "#796f61",
    },
}


def listbox_style(theme):
    return {
        "background": theme["field"], "foreground": theme["text"],
        "selectbackground": theme["selection"], "selectforeground": theme["selected_text"],
        "highlightbackground": theme["border"], "highlightcolor": theme["accent"],
        "highlightthickness": 1, "borderwidth": 0, "selectborderwidth": 0,
    }


def configure_theme(window, name):
    theme = THEMES[name]
    style = ttk.Style(window)
    style.theme_use("clam")
    style.configure(".", background=theme["background"], foreground=theme["text"])
    style.configure("TFrame", background=theme["background"])
    style.configure("TLabel", background=theme["background"], foreground=theme["text"])
    style.configure("TButton", background=theme["button"], foreground=theme["text"],
                    bordercolor=theme["button_border"], lightcolor=theme["button_border"],
                    darkcolor=theme["button_dark"], padding=(8, 5))
    style.map("TButton", background=[("pressed", theme["selection"]), ("active", theme["button_active"])],
              foreground=[("disabled", theme["disabled_text"]), ("pressed", theme["selected_text"]),
                          ("active", theme["active_text"])])
    style.configure("TEntry", fieldbackground=theme["field"], foreground=theme["text"],
                    insertcolor=theme["text"], bordercolor=theme["border"])
    style.configure("TCombobox", fieldbackground=theme["field"], foreground=theme["text"],
                    background=theme["button"], arrowcolor=theme["accent"], bordercolor=theme["border"])
    style.map("TCombobox", fieldbackground=[("readonly", theme["field"])],
              foreground=[("readonly", theme["text"])], selectbackground=[("readonly", theme["field"])],
              selectforeground=[("readonly", theme["text"])])
    style.configure("Vertical.TScrollbar", background=theme["button"], troughcolor=theme["field"],
                    arrowcolor=theme["accent"], bordercolor=theme["border"])
    window.configure(background=theme["background"])


def configure_combobox_popup(combobox, name):
    theme = THEMES[name]
    popup = combobox.tk.call("ttk::combobox::PopdownWindow", combobox)
    combobox.tk.call(f"{popup}.f.l", "configure",
                     "-background", theme["field"], "-foreground", theme["text"],
                     "-selectbackground", theme["selection"], "-selectforeground", theme["selected_text"])


def default_backup_path(service, system=None):
    system = system or platform.system()
    home = Path.home()
    if system == "Windows":
        roots = {
            "OneDrive": home / "OneDrive",
            "Dropbox": home / "Dropbox",
            "Google Drive": home / "Google Drive" / "My Drive",
        }
    elif system == "Darwin":
        cloud_storage = home / "Library" / "CloudStorage"
        roots = {
            "OneDrive": cloud_storage / "OneDrive-Personal",
            "Dropbox": cloud_storage / "Dropbox",
            "Google Drive": cloud_storage / "GoogleDrive",
        }
        if service == "Google Drive":
            matches = sorted(cloud_storage.glob("GoogleDrive-*"), key=lambda path: path.name.casefold())
            if matches:
                roots["Google Drive"] = matches[0] / "My Drive"
    else:
        raise RuntimeError("Only Windows and macOS are supported.")
    if service == "Custom":
        return None
    try:
        return str(roots[service] / "WoW-WTF")
    except KeyError:
        raise ValueError(f"Unknown cloud drive: {service}") from None


def defaults():
    system = platform.system()
    if system == "Windows":
        game = r"C:\Games\World of Warcraft"
    elif system == "Darwin":
        game = "/Applications/World of Warcraft"
    else:
        raise RuntimeError("Only Windows and macOS are supported.")
    return {
        "game": game,
        "cloud_service": "OneDrive",
        "theme": "Dark",
        "backup": default_backup_path("OneDrive", system),
        "clients": ["_retail_"],
        "addons": [],
    }


def prepare_backup_folder(backup):
    path = Path(backup).expanduser()
    if path.is_dir():
        return "exists"
    if path.exists():
        raise ValueError(f"Backup path exists but is not a folder: {path}")
    if not path.parent.is_dir():
        return "parent_missing"
    path.mkdir()
    return "created"


def load_config():
    config = defaults()
    if CONFIG_PATH.exists():
        with CONFIG_PATH.open(encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict):
            raise ValueError("The configuration must be a JSON object.")
        for key in ("game", "backup"):
            if key in data:
                if not isinstance(data[key], str):
                    raise ValueError(f"Configuration field {key} must be a string.")
                config[key] = data[key]
        if "cloud_service" in data:
            if not isinstance(data["cloud_service"], str) or data["cloud_service"] not in CLOUD_SERVICES:
                raise ValueError(f"Configuration field cloud_service must be one of: {', '.join(CLOUD_SERVICES)}.")
            config["cloud_service"] = data["cloud_service"]
        if "theme" in data:
            if not isinstance(data["theme"], str) or data["theme"] not in THEMES:
                raise ValueError(f"Configuration field theme must be one of: {', '.join(THEMES)}.")
            config["theme"] = data["theme"]
        for key in ("clients", "addons"):
            if key in data:
                if not isinstance(data[key], list) or not all(isinstance(item, str) for item in data[key]):
                    raise ValueError(f"Configuration field {key} must be a list of strings.")
                config[key] = data[key]
    return config


def save_config(config):
    with CONFIG_PATH.open("w", encoding="utf-8") as file:
        json.dump(config, file, indent=2, ensure_ascii=False)
        file.write("\n")


def valid_client(name):
    return name.startswith("_") and name.endswith("_") and name not in ("_", "__") and \
        "/" not in name and "\\" not in name and ":" not in name


def roots(game, backup, require_both=True):
    if not game.strip() or not backup.strip():
        raise ValueError("Enter both the game and cloud-drive backup folders.")
    game_path = Path(game).expanduser().resolve()
    backup_path = Path(backup).expanduser().resolve()
    if game_path == backup_path or game_path in backup_path.parents or backup_path in game_path.parents:
        raise ValueError("Game and backup folders must be separate, non-overlapping folders.")
    if require_both:
        for label, path in (("Game", game_path), ("Backup", backup_path)):
            if not path.is_dir():
                raise ValueError(f"{label} folder does not exist: {path}")
    elif not game_path.is_dir() and not backup_path.is_dir():
        raise ValueError("Neither the game folder nor the backup folder exists.")
    return game_path, backup_path


def discover_clients(game, backup):
    clients = set(DEFAULT_CLIENTS)
    for root in (game, backup):
        if root.is_dir():
            for child in root.iterdir():
                if valid_client(child.name) and child.is_dir() and not child.is_symlink():
                    clients.add(child.name)
    return sorted(clients, key=str.casefold)


def saved_variables(client_root):
    """Yield paths relative to a client, without following symbolic links."""
    account = client_root / "WTF" / "Account"
    for part in (client_root, client_root / "WTF", account):
        if part.is_symlink():
            raise ValueError(f"Symbolic links inside a client are not supported: {part}")
    if not account.exists():
        return

    def walk_error(error):
        raise error

    for current, dirs, files in os.walk(account, onerror=walk_error, followlinks=False):
        folder = Path(current)
        for name in dirs:
            if (folder / name).is_symlink():
                raise ValueError(f"Symbolic links inside Account are not supported: {folder / name}")
        if folder.name.casefold() != "savedvariables":
            continue
        for name in files:
            path = folder / name
            if path.suffix.casefold() == ".lua":
                if path.is_symlink():
                    raise ValueError(f"Symbolic links are not supported: {path}")
                yield path.relative_to(client_root)


def scan(game, backup, clients):
    addons = set()
    for root in (game, backup):
        for client in clients:
            if not valid_client(client):
                raise ValueError(f"Invalid client name: {client}")
            client_root = root / client
            if client_root.is_dir():
                addons.update(path.name for path in saved_variables(client_root))
    return sorted(addons, key=str.casefold)


def make_plan(source, destination, clients, addons):
    if not clients:
        raise ValueError("Select at least one game client.")
    if not addons:
        raise ValueError("Select at least one addon using Scan addons.")
    selected = {name.casefold() for name in addons}
    plan = []
    missing = []
    seen = set()
    for client in clients:
        if not valid_client(client):
            raise ValueError(f"Invalid client name: {client}")
        client_root = source / client
        if not (client_root / "WTF" / "Account").is_dir():
            missing.append(client)
            continue
        for relative in saved_variables(client_root):
            if relative.name.casefold() not in selected:
                continue
            target_relative = Path(client) / relative
            key = str(target_relative).replace("\\", "/").casefold()
            if key in seen:
                raise ValueError(f"Paths collide on a case-insensitive filesystem: {target_relative}")
            seen.add(key)
            target = destination / target_relative
            # Never write through an existing link, including links in parent directories.
            for part in (destination / Path(*target_relative.parts[:i])
                         for i in range(1, len(target_relative.parts) + 1)):
                if part.is_symlink():
                    raise ValueError(f"Destination contains a symbolic link: {part}")
            plan.append((client_root / relative, target))
    return plan, missing


def copy_plan(plan):
    copied = 0
    errors = []
    for source, target in plan:
        temp_name = None
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            # Write a complete temporary file before replacing the destination.
            with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".wow-wtf-", delete=False) as temp:
                temp_name = temp.name
            shutil.copy2(source, temp_name)
            os.replace(temp_name, target)
            temp_name = None
            copied += 1
        except OSError as error:
            errors.append(f"{source} -> {target}: {error}")
        finally:
            if temp_name is not None:
                try:
                    os.unlink(temp_name)
                except OSError as error:
                    errors.append(f"Could not remove temporary file {temp_name}: {error}")
    return copied, errors


class App:
    def __init__(self, window, config):
        self.window = window
        self.config = config
        self.events = queue.Queue()
        self.busy = False
        configure_theme(window, config["theme"])
        window.title(f"WoW WTF Backup v{__version__}")
        window.geometry("760x640")
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.bind("<Escape>", lambda _event: self.close())
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        self.game = tk.StringVar(value=config["game"])
        self.cloud_service = tk.StringVar(value=config["cloud_service"])
        self.theme = tk.StringVar(value=config["theme"])
        self.backup = tk.StringVar(value=config["backup"])
        ttk.Label(frame, text="WoW game folder").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.game).grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Button(frame, text="Browse...", command=lambda: self.browse(self.game)).grid(row=0, column=2)
        ttk.Label(frame, text="Cloud drive").grid(row=1, column=0, sticky="w", pady=4)
        services = ttk.Combobox(frame, textvariable=self.cloud_service, values=CLOUD_SERVICES, state="readonly")
        services.grid(row=1, column=1, sticky="w", padx=8)
        services.bind("<<ComboboxSelected>>", self.cloud_service_changed)
        services.configure(postcommand=lambda: configure_combobox_popup(services, self.theme.get()))
        theme_frame = ttk.Frame(frame)
        theme_frame.grid(row=1, column=2, sticky="e")
        ttk.Label(theme_frame, text="Theme:").pack(side="left", padx=(0, 4))
        theme_selector = ttk.Combobox(theme_frame, textvariable=self.theme, values=tuple(THEMES),
                                     state="readonly", width=6)
        theme_selector.pack(side="left")
        theme_selector.bind("<<ComboboxSelected>>", self.theme_changed)
        theme_selector.configure(postcommand=lambda: configure_combobox_popup(theme_selector, self.theme.get()))
        ttk.Label(frame, text="Cloud drive backup folder").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.backup).grid(row=2, column=1, sticky="ew", padx=8)
        ttk.Button(frame, text="Browse...", command=lambda: self.browse(self.backup)).grid(row=2, column=2)
        self.backup_status = tk.StringVar()
        self.backup.trace_add("write", lambda *_args: self.update_backup_status())
        ttk.Label(frame, textvariable=self.backup_status, wraplength=720).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(0, 4))
        ttk.Label(frame, text="Game clients (click to toggle):").grid(row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))
        self.clients = tk.Listbox(frame, selectmode="multiple", exportselection=False, height=5,
                                  **listbox_style(THEMES[self.theme.get()]))
        self.clients.grid(row=5, column=0, columnspan=3, sticky="ew")
        ttk.Button(frame, text="Scan addons...", command=self.start_scan).grid(row=6, column=0, sticky="w", pady=(12, 4))
        ttk.Label(frame, text="Selected addons:").grid(row=7, column=0, columnspan=3, sticky="w")
        self.addons = tk.Listbox(frame, exportselection=False, height=8, **listbox_style(THEMES[self.theme.get()]))
        self.addons.grid(row=8, column=0, columnspan=3, sticky="nsew")
        frame.rowconfigure(8, weight=1)
        actions = ttk.Frame(frame)
        actions.grid(row=9, column=0, columnspan=3, sticky="w", pady=10)
        ttk.Button(actions, text="Save settings", command=self.save).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Backup to cloud drive", command=lambda: self.start_copy(False)).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Restore from cloud drive", command=lambda: self.start_copy(True)).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Exit", command=self.close).pack(side="left")
        self.status = tk.StringVar(value="Close WoW before backing up or restoring.")
        ttk.Label(frame, textvariable=self.status, wraplength=720).grid(row=10, column=0, columnspan=3, sticky="w")
        self.update_clients(sorted(set(DEFAULT_CLIENTS + config["clients"]), key=str.casefold), config["clients"])
        self.update_addons()
        self.update_backup_status(create=True)
        window.after(100, self.poll)

    def close(self):
        if self.busy:
            messagebox.showinfo("Please wait", "Wait for the current operation to finish.", parent=self.window)
        else:
            self.window.destroy()

    def browse(self, variable):
        path = filedialog.askdirectory(initialdir=variable.get() or str(Path.home()))
        if path:
            variable.set(path)

    def cloud_service_changed(self, _event=None):
        path = default_backup_path(self.cloud_service.get())
        if path is not None:
            self.backup.set(path)
        self.update_backup_status(create=True)

    def theme_changed(self, _event=None):
        theme = THEMES[self.theme.get()]
        configure_theme(self.window, self.theme.get())
        self.clients.configure(**listbox_style(theme))
        self.addons.configure(**listbox_style(theme))

    def update_backup_status(self, create=False):
        path_text = self.backup.get().strip()
        if not path_text:
            self.backup_status.set("Enter a cloud drive backup folder.")
            return
        path = Path(path_text).expanduser()
        try:
            if create:
                roots(self.game.get().strip(), path_text, require_both=False)
                result = prepare_backup_folder(path)
            elif path.is_dir():
                result = "exists"
            elif path.exists():
                result = "not_directory"
            elif not path.parent.is_dir():
                result = "parent_missing"
            else:
                result = "missing"
        except (OSError, ValueError) as error:
            self.backup_status.set(f"Could not prepare backup folder: {error}")
            return
        if result == "exists":
            self.backup_status.set("Backup folder exists.")
        elif result == "created":
            self.backup_status.set(f"Created backup folder: {path}")
        elif result == "not_directory":
            self.backup_status.set(f"Path exists but is not a folder: {path}")
        elif result == "parent_missing":
            self.backup_status.set(f"Cloud drive folder not found: {path.parent}")
        else:
            self.backup_status.set(f"Backup folder does not exist: {path}")

    def update_clients(self, names, selected):
        self.clients.delete(0, tk.END)
        for index, name in enumerate(names):
            self.clients.insert(tk.END, name)
            if name in selected:
                self.clients.selection_set(index)

    def update_addons(self):
        self.addons.delete(0, tk.END)
        for name in sorted(self.config["addons"], key=str.casefold):
            self.addons.insert(tk.END, name)

    def values(self):
        return {
            "game": self.game.get().strip(),
            "cloud_service": self.cloud_service.get(),
            "theme": self.theme.get(),
            "backup": self.backup.get().strip(),
            "clients": [self.clients.get(i) for i in self.clients.curselection()],
            "addons": self.config["addons"][:],
        }

    def save(self):
        try:
            config = self.values()
            self.update_backup_status(create=True)
            roots(config["game"], config["backup"], require_both=False)
            save_config(config)
            self.config = config
            self.status.set(f"Settings saved to {CONFIG_PATH}")
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not save settings", str(error), parent=self.window)

    def run_worker(self, label, work):
        if self.busy:
            messagebox.showinfo("Please wait", "An operation is already running.", parent=self.window)
            return
        self.busy = True
        self.status.set(label)

        def run():
            try:
                self.events.put(("result", work()))
            except (OSError, ValueError) as error:
                self.events.put(("error", str(error)))
        threading.Thread(target=run, daemon=True).start()

    def poll(self):
        try:
            kind, result = self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            self.status.set("Ready. Close WoW before backing up or restoring.")
            if kind == "error":
                messagebox.showerror("Operation failed", result, parent=self.window)
            elif result[0] == "scan":
                self.show_scan(*result[1:])
            elif result[0] == "plan":
                self.confirm_plan(*result[1:])
            elif result[0] == "copy":
                copied, errors = result[1:]
                text = f"Copied {copied} file(s)."
                if errors:
                    messagebox.showerror("Copy completed with errors", text + "\n\n" + "\n".join(errors), parent=self.window)
                else:
                    messagebox.showinfo("Copy complete", text, parent=self.window)
        self.window.after(100, self.poll)

    def start_scan(self):
        config = self.values()

        def work():
            game, backup = roots(config["game"], config["backup"], require_both=False)
            clients = sorted(set(discover_clients(game, backup) + config["clients"]), key=str.casefold)
            return "scan", clients, scan(game, backup, clients), config["clients"]
        self.run_worker("Scanning game and backup folders...", work)

    def show_scan(self, clients, addons, selected_clients):
        self.update_clients(clients, selected_clients)
        dialog = tk.Toplevel(self.window)
        dialog.configure(background=THEMES[self.theme.get()]["background"])
        dialog.title("Choose addons")
        dialog.geometry("550x500")
        dialog.transient(self.window)
        dialog.grab_set()
        ttk.Label(dialog, text="Click to toggle addons. Matching filenames are included for all selected clients and accounts.",
                  wraplength=520).pack(anchor="w", padx=10, pady=10)
        container = ttk.Frame(dialog)
        container.pack(fill="both", expand=True, padx=10)
        listing = tk.Listbox(container, selectmode="multiple", exportselection=False,
                             **listbox_style(THEMES[self.theme.get()]))
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=listing.yview)
        listing.configure(yscrollcommand=scrollbar.set)
        listing.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        # Retain saved selections even if a particular addon is currently absent.
        names = sorted(set(addons + self.config["addons"]), key=str.casefold)
        for index, name in enumerate(names):
            listing.insert(tk.END, name)
            if name in self.config["addons"]:
                listing.selection_set(index)

        def apply():
            self.config["addons"] = [listing.get(i) for i in listing.curselection()]
            self.update_addons()
            dialog.destroy()
            self.save()
        ttk.Button(dialog, text="Apply and save", command=apply).pack(pady=10)
        if not addons:
            messagebox.showinfo("No addons found", "No .lua files were found in SavedVariables folders.", parent=dialog)

    def start_copy(self, restore):
        config = self.values()

        def work():
            roots(config["game"], config["backup"], require_both=False)
            prepare_backup_folder(config["backup"])
            game, backup = roots(config["game"], config["backup"])
            source, destination = (backup, game) if restore else (game, backup)
            plan, missing = make_plan(source, destination, config["clients"], config["addons"])
            return "plan", plan, missing, restore
        self.run_worker("Preparing file list...", work)

    def confirm_plan(self, plan, missing, restore):
        direction = "restore from the cloud drive" if restore else "back up to the cloud drive"
        warning = ""
        if missing:
            warning = "\nNo source Account folder for: " + ", ".join(missing) + "."
        if not plan:
            messagebox.showwarning("Nothing to copy", "No selected files were found." + warning, parent=self.window)
            return
        overwrites = sum(target.exists() for _, target in plan)
        text = (f"Ready to {direction}: {len(plan)} file(s), including {overwrites} existing destination file(s)."
                f"{warning}\n\nExisting files will be overwritten regardless of age. Close WoW first. Continue?")
        if messagebox.askyesno("Confirm copy", text, parent=self.window):
            self.run_worker("Copying files...", lambda: ("copy", *copy_plan(plan)))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Back up selected World of Warcraft addon settings.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.parse_args(argv)

    global tk, filedialog, messagebox, ttk
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        print("Tkinter is not installed. Install a Python distribution that includes Tkinter.", file=sys.stderr)
        return 1
    window = tk.Tk()
    window.withdraw()
    try:
        config = load_config()
    except (OSError, ValueError, RuntimeError) as error:
        messagebox.showerror("Cannot start WoW WTF Backup", str(error), parent=window)
        window.destroy()
        return 1
    window.deiconify()
    App(window, config)
    window.mainloop()


if __name__ == "__main__":
    sys.exit(main())
