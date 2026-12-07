"""Update the Buildozer Python scripts from GitHub.

Same job as Update_Buildozer_Python.bat, from inside Python:
downloads the repository and copies its "__Python__" folder into
Documents\\Buildozer\\__Python__. Existing files are replaced, missing files
and folders are created, nothing is ever deleted.

Add an "Update" button to a Tkinter tool (2 lines):

    from buildozer_updater import add_update_button
    add_update_button(my_frame)              # packed; or .grid(...) yourself

Other entry points:
    update()                  -> UpdateResult, no UI
    open_update_window()      -> standalone window with log
    python buildozer_updater.py         (window)
    python buildozer_updater.py --cli   (console only)

Standard library only.
"""

import hashlib
import io
import os
import queue
import sys
import threading
import urllib.request
import zipfile

# ----- Settings ------------------------------------------------------------
REPO = "MathieuREBOLLEDO/Buildozer-CameraScript"
BRANCH = "main"
REPO_FOLDER = "__Python__"          # folder of the repo copied to the target
LANGUAGE = "fr"                     # "en" or "fr"
TIMEOUT_S = 60

ZIP_URL = os.environ.get(
    "BZ_ZIP_URL", f"https://github.com/{REPO}/archive/refs/heads/{BRANCH}.zip")

# ----- Theme (only used by the standalone window) --------------------------
THEME = {
    "bg": "#1b1f24",
    "surface": "#242a31",
    "line": "#2e353d",
    "text": "#e7e2d8",
    "muted": "#8a929c",
    "accent": "#e3a23b",        # the one thing to act on: the Update button
    "accent_text": "#1b1f24",
    "ok": "#73c48a",
    "info": "#6fa8dc",
    "warn": "#e0c25a",
    "error": "#e3706a",
    "font_title": ("Bahnschrift SemiBold", 14),
    "font_body": ("Bahnschrift", 10),
    "font_mono": ("Cascadia Mono", 9),
}

# ----- Texts (English is the reference) ------------------------------------
TEXTS = {
    "en": {
        "button": "Update scripts",
        "updating": "Updating...",
        "window_title": "Buildozer - Scripts update",
        "header": "Buildozer scripts",
        "target": "Destination",
        "empty_log": "Click “Update scripts” to fetch the latest version from GitHub.",
        "close": "Close",
        "downloading": "Downloading {0}",
        "created": "Folder created: {0}",
        "new": "+ new       {0}",
        "updated": "~ updated   {0}",
        "failed": "! failed    {0}  ({1})",
        "summary": "{0} new, {1} updated, {2} unchanged, {3} failed.",
        "restart": "Restart the tool to use the new versions.",
        "locked": "Failed files may be in use: close Buildozer and update again.",
        "up_to_date": "Everything is already up to date.",
        "err_download": "Download failed. Check the network connection.\n{0}",
        "err_archive": "The downloaded file is not a valid archive (empty repository?).",
        "err_no_folder": "The repository has no “{0}” folder: nothing to copy.",
        "done_title": "Update finished",
        "error_title": "Update failed",
    },
    "fr": {
        "button": "Mettre à jour les scripts",
        "updating": "Mise à jour...",
        "window_title": "Buildozer - Mise à jour des scripts",
        "header": "Scripts Buildozer",
        "target": "Destination",
        "empty_log": "Clique sur « Mettre à jour les scripts » pour récupérer la dernière version depuis GitHub.",
        "close": "Fermer",
        "downloading": "Téléchargement de {0}",
        "created": "Dossier créé : {0}",
        "new": "+ nouveau   {0}",
        "updated": "~ mis à jour {0}",
        "failed": "! échec     {0}  ({1})",
        "summary": "{0} nouveau(x), {1} mis à jour, {2} inchangé(s), {3} échec(s).",
        "restart": "Relance l'outil pour utiliser les nouvelles versions.",
        "locked": "Les fichiers en échec sont peut-être ouverts : ferme Buildozer et relance la mise à jour.",
        "up_to_date": "Tout est déjà à jour.",
        "err_download": "Échec du téléchargement. Vérifie la connexion réseau.\n{0}",
        "err_archive": "Le fichier téléchargé n'est pas une archive valide (dépôt vide ?).",
        "err_no_folder": "Le dépôt ne contient pas de dossier « {0} » : rien à copier.",
        "done_title": "Mise à jour terminée",
        "error_title": "Échec de la mise à jour",
    },
}


def tr(key, *args):
    """Translated text for key, formatted with args."""
    table = TEXTS.get(LANGUAGE, TEXTS["en"])
    return table.get(key, TEXTS["en"][key]).format(*args)


# ----- Core ----------------------------------------------------------------
def documents_dir():
    """The user's Documents folder, following OneDrive / GPO redirection."""
    if sys.platform == "win32":
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_PERSONAL = 5 (Documents), SHGFP_TYPE_CURRENT = 0
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:
            return buf.value
    return os.path.join(os.path.expanduser("~"), "Documents")


def default_target():
    return os.environ.get("BZ_TARGET") or os.path.join(
        documents_dir(), "Buildozer", "__Python__")


class UpdateError(Exception):
    """Update could not run at all (network, archive, repository layout)."""


class UpdateResult:
    def __init__(self, target):
        self.target = target
        self.new = []
        self.updated = []
        self.unchanged = []
        self.failed = []            # list of (relative path, reason)

    @property
    def changed(self):
        return bool(self.new or self.updated)

    def summary(self):
        return tr("summary", len(self.new), len(self.updated),
                  len(self.unchanged), len(self.failed))


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def update(target=None, log=None):
    """Download the repository and copy its scripts into target.

    log: optional callable(kind, text), kind in
         "info", "created", "new", "updated", "failed".
    Returns an UpdateResult; raises UpdateError if nothing could be copied.
    """
    target = os.path.abspath(target or default_target())
    log = log or (lambda kind, text: None)
    result = UpdateResult(target)

    # 1. Download (uses the Windows proxy settings automatically)
    log("info", tr("downloading", ZIP_URL))
    try:
        req = urllib.request.Request(ZIP_URL, headers={"User-Agent": "buildozer-updater"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            data = resp.read()
    except Exception as exc:                      # network, proxy, HTTP error
        raise UpdateError(tr("err_download", exc)) from exc

    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise UpdateError(tr("err_archive")) from exc

    # 2. GitHub zips hold one top folder: <repo>-<branch>/
    names = archive.namelist()
    top = names[0].split("/", 1)[0] if names else ""
    prefix = f"{top}/{REPO_FOLDER}/"
    entries = [n for n in names if n.startswith(prefix) and not n.endswith("/")]
    if not entries:
        raise UpdateError(tr("err_no_folder", REPO_FOLDER))

    # 3. Copy: replace changed files, create missing ones, delete nothing
    if not os.path.isdir(target):
        os.makedirs(target, exist_ok=True)
        log("created", tr("created", target))

    for name in entries:
        rel = name[len(prefix):].replace("/", os.sep)
        dest = os.path.join(target, rel)
        try:
            content = archive.read(name)
            exists = os.path.isfile(dest)
            if exists and _file_sha256(dest) == _sha256(content):
                result.unchanged.append(rel)
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".bz_tmp"
            with open(tmp, "wb") as f:
                f.write(content)
            try:
                os.replace(tmp, dest)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
            if exists:
                result.updated.append(rel)
                log("updated", tr("updated", rel))
            else:
                result.new.append(rel)
                log("new", tr("new", rel))
        except OSError as exc:
            reason = exc.strerror or str(exc)
            result.failed.append((rel, reason))
            log("failed", tr("failed", rel, reason))

    return result


def result_message(result):
    """Text shown to the user after an update."""
    lines = [result.summary()]
    if result.failed:
        lines.append(tr("locked"))
    elif result.changed:
        lines.append(tr("restart"))
    else:
        lines.append(tr("up_to_date"))
    return "\n\n".join(lines)


# ----- Tkinter -------------------------------------------------------------
def _run_in_background(widget, log, on_finish, target=None):
    """Run update() in a thread; deliver log lines and the outcome on the Tk thread."""
    events = queue.Queue()

    def work():
        try:
            res = update(target, log=lambda k, t: events.put(("log", (k, t))))
            events.put(("done", res))
        except UpdateError as exc:
            events.put(("error", str(exc)))
        except Exception as exc:                  # never leave the UI stuck
            events.put(("error", repr(exc)))

    def poll():
        try:
            while True:
                kind, payload = events.get_nowait()
                if kind == "log":
                    log(*payload)
                else:
                    on_finish(kind, payload)
                    return
        except queue.Empty:
            widget.after(100, poll)

    threading.Thread(target=work, daemon=True).start()
    widget.after(100, poll)


def make_update_button(parent, target=None, style=None):
    """A ttk.Button that runs the update and reports in a message box.

    Not packed: place it with .pack() / .grid() like any widget.
    """
    from tkinter import ttk, messagebox

    kwargs = {"text": tr("button")}
    if style:
        kwargs["style"] = style
    button = ttk.Button(parent, **kwargs)

    def finish(kind, payload):
        button.configure(state="normal", text=tr("button"))
        if kind == "error":
            messagebox.showerror(tr("error_title"), payload, parent=button)
        elif payload.failed:
            messagebox.showwarning(tr("done_title"), result_message(payload), parent=button)
        else:
            messagebox.showinfo(tr("done_title"), result_message(payload), parent=button)

    def click():
        button.configure(state="disabled", text=tr("updating"))
        _run_in_background(button, lambda k, t: None, finish, target)

    button.configure(command=click)
    return button


def add_update_button(parent, target=None, **pack_options):
    """Create the update button and pack it into parent. Returns the button."""
    button = make_update_button(parent, target)
    button.pack(**(pack_options or {"padx": 8, "pady": 8}))
    return button


def _elide(text, font, max_px):
    """Shorten text in the middle with an ellipsis until it fits max_px."""
    if font.measure(text) <= max_px:
        return text
    keep = len(text)
    while keep > 8:
        keep -= 2
        head, tail = text[:keep // 3], text[-(keep - keep // 3):]
        short = f"{head}…{tail}"
        if font.measure(short) <= max_px:
            return short
    return text[:8] + "…"


def open_update_window(master=None, target=None):
    """Standalone window: destination, live log and the Update button."""
    import tkinter as tk
    from tkinter import ttk

    t = THEME
    target = os.path.abspath(target or default_target())
    win = tk.Toplevel(master) if master else tk.Tk()
    win.title(tr("window_title"))
    win.configure(bg=t["bg"])
    win.geometry("620x400")
    win.minsize(460, 300)

    style = ttk.Style(win)
    style.theme_use("clam")
    style.configure("Bz.Primary.TButton", font=t["font_body"], padding=(14, 6),
                    background=t["accent"], foreground=t["accent_text"],
                    bordercolor=t["accent"], focuscolor=t["accent"])
    style.map("Bz.Primary.TButton",
              background=[("disabled", t["line"]), ("active", "#f0b552")],
              foreground=[("disabled", t["muted"])])
    style.configure("Bz.TButton", font=t["font_body"], padding=(12, 6),
                    background=t["surface"], foreground=t["text"],
                    bordercolor=t["line"], focuscolor=t["surface"])
    style.map("Bz.TButton", background=[("active", t["line"])])

    # Header: title over a faint ruled background, destination in mono
    header = tk.Canvas(win, height=64, bg=t["bg"], highlightthickness=0)
    header.pack(fill="x")
    import tkinter.font as tkfont
    mono = tkfont.Font(win, font=t["font_mono"])

    def draw_header(_event=None):
        header.delete("all")
        w = header.winfo_width()
        for y in range(6, 64, 6):
            header.create_line(0, y, w, y, fill=t["surface"])
        header.create_rectangle(0, 0, 4, 64, fill=t["accent"], width=0)
        header.create_text(18, 20, anchor="w", text=tr("header"),
                           fill=t["text"], font=t["font_title"])
        prefix = f"{tr('target')}  "
        room = w - 36 - mono.measure(prefix)
        header.create_text(18, 46, anchor="w", fill=t["muted"], font=t["font_mono"],
                           text=prefix + _elide(target, mono, room))
    header.bind("<Configure>", draw_header)

    # Footer first, so the log never pushes it out of the window
    footer = tk.Frame(win, bg=t["bg"])
    footer.pack(side="bottom", fill="x", padx=16, pady=12)

    # Body: log
    body = tk.Frame(win, bg=t["line"], padx=1, pady=1)
    body.pack(fill="both", expand=True, padx=16, pady=(8, 0))
    log_box = tk.Text(body, height=8, bg=t["surface"], fg=t["text"], font=t["font_mono"],
                      relief="flat", padx=10, pady=8, wrap="word",
                      insertbackground=t["text"], highlightthickness=0)
    log_box.pack(fill="both", expand=True)
    for kind, color in (("info", t["muted"]), ("created", t["info"]), ("new", t["ok"]),
                        ("updated", t["warn"]), ("failed", t["error"]),
                        ("summary_ok", t["ok"]), ("summary_bad", t["error"]),
                        ("empty", t["muted"])):
        log_box.tag_configure(kind, foreground=color)
    log_box.insert("end", tr("empty_log"), "empty")
    log_box.configure(state="disabled")

    def write(kind, text, clear=False):
        log_box.configure(state="normal")
        if clear:
            log_box.delete("1.0", "end")
        log_box.insert("end", text + "\n", kind)
        log_box.see("end")
        log_box.configure(state="disabled")

    # Footer: grouped buttons, one primary
    update_btn = ttk.Button(footer, text=tr("button"), style="Bz.Primary.TButton")
    update_btn.pack(side="right")
    ttk.Button(footer, text=tr("close"), style="Bz.TButton",
               command=win.destroy).pack(side="right", padx=(0, 8))

    def finish(kind, payload):
        update_btn.configure(state="normal", text=tr("button"))
        if kind == "error":
            write("failed", payload)
            return
        write("summary_bad" if payload.failed else "summary_ok", "\n" + result_message(payload))

    def click():
        update_btn.configure(state="disabled", text=tr("updating"))
        write("info", tr("downloading", ZIP_URL), clear=True)
        _run_in_background(win, lambda k, txt: k != "info" and write(k, txt), finish, target)

    update_btn.configure(command=click)
    if master is None:
        win.mainloop()
    return win


# ----- Command line --------------------------------------------------------
def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--cli" not in argv:
        try:
            open_update_window()
            return 0
        except ImportError:
            pass                                  # no Tkinter: fall back to console
    try:
        res = update(log=lambda kind, text: print(text))
    except UpdateError as exc:
        print(exc)
        return 1
    print()
    print(result_message(res))
    return 1 if res.failed else 0


if __name__ == "__main__":
    sys.exit(main())
