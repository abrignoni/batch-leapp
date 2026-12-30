#!/usr/bin/env python3
"""
batch_leapp_gui.py — a small Tkinter front-end for batch_leapp.

Pick an input directory of extractions, an output directory, and a LEAPP tool (a .py
script OR a compiled binary / macOS .app), then run the whole batch with a live
log. Shares the exact engine the CLI uses (batch_leapp.run_batch).

    python batch_leapp_gui.py
"""

import json
import os
import queue
import shlex
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

import batch_leapp as core


def _config_dir() -> Path:
    """Per-OS folder for batch-leapp's own GUI settings (recent paths)."""
    home = Path.home()
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or (home / "AppData" / "Roaming")
        return Path(base) / "BatchLEAPP"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "BatchLEAPP"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return (Path(xdg) if xdg else home / ".config") / "BatchLEAPP"


class History:
    """Remembers recently used input dirs, output dirs, and LEAPP tools so the
    GUI can prefill and offer them again. Stored as JSON in the config dir."""
    LIMIT = 10
    KEYS = ("input_dirs", "output_dirs", "leapp_tools")

    def __init__(self):
        self.path = _config_dir() / "history.json"
        self.data = {k: [] for k in self.KEYS}
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            for k in self.KEYS:
                if isinstance(loaded.get(k), list):
                    self.data[k] = [str(p) for p in loaded[k]]
        except (OSError, ValueError):
            pass

    def recent(self, key):
        return self.data.get(key, [])

    def most_recent(self, key):
        vals = self.data.get(key, [])
        return vals[0] if vals else ""

    def add(self, key, value):
        if not value:
            return
        vals = [p for p in self.data.get(key, []) if p != value]
        vals.insert(0, value)
        self.data[key] = vals[:self.LIMIT]
        self._save()

    def clear(self, key):
        self.data[key] = []
        self._save()

    def _save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass


DONE = "__DONE__"      # sentinel pushed on the queue when a run finishes

# leapps.org palette (mirrors css/global.css).
GOLD = "#F5C020"
GOLD_DK = "#D4A010"
OFF_BLACK = "#0E0E0E"
SURFACE = "#161616"
SURFACE2 = "#1C1C1C"
BORDER = "#2C2C2C"
TEXT = "#F0EDE6"
MUTED = "#888888"
OK_GREEN = "#A4C639"
FAIL_RED = "#E30613"
# batch-leapp brand accent (its color on leapps.org) — used for the GUI chrome.
ACCENT = "#E8762D"
ACCENT_DK = "#C25E1E"
# Native "this is a link" pointer (Safari-style finger on macOS).
LINK_CURSOR = "pointinghand" if sys.platform == "darwin" else "hand2"

# High-resolution logo rendered at header size (no runtime upscaling).
GUI_LOGO_DATA_URI = "data:image/png;base64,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"


def detect_leapp():
    """Best-effort guess at an installed LEAPP tool to prefill the field."""
    import shutil
    for name in core.LEAPP_NAMES:
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "darwin":
        # Only the tools batch_leapp drives: '*LEAPP*.app' also matches this app
        # itself and others that take no -t/-i/-o arguments.
        for app in sorted(Path("/Applications").glob("*[lL][eE][aA][pP][pP]*.app")):
            if (app.stem.lower() in core.LEAPP_NAMES
                    and not core.is_gui_build(app)):
                return str(app)
    return ""


def open_path(path):
    """Open a file/folder with the OS default handler."""
    path = str(path)
    if sys.platform == "darwin":
        subprocess.Popen(["open", path])
    elif sys.platform == "win32":
        os.startfile(path)            # noqa: S606 (intended)
    else:
        subprocess.Popen(["xdg-open", path])


class BatchLeappGUI:
    def __init__(self, root):
        self.root = root
        root.title("Batch LEAPP")
        root.minsize(760, 560)

        self.q = queue.Queue()
        self.stop_event = threading.Event()
        self.worker = None
        self.last_index = None
        self.last_output = None
        self.history = History()

        # Prefill from history (last used), falling back to auto-detection.
        self.input_dir = tk.StringVar(value=self.history.most_recent("input_dirs"))
        self.output_dir = tk.StringVar(value=self.history.most_recent("output_dirs"))
        self.leapp = tk.StringVar(
            value=self.history.most_recent("leapp_tools") or detect_leapp())
        self.ftype = tk.StringVar(value="auto")
        self.jobs = tk.IntVar(value=1)
        self.skip_existing = tk.BooleanVar(value=False)
        self.dry_run = tk.BooleanVar(value=False)
        self.hashes = tk.BooleanVar(value=True)
        self.extra = tk.StringVar()

        self._apply_theme()
        self._build()
        self._set_window_icon()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._drain)

    # ---- theming ---------------------------------------------------------
    def _apply_theme(self):
        self.root.configure(bg=OFF_BLACK)
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=OFF_BLACK, foreground=TEXT,
                        fieldbackground=SURFACE2, bordercolor=BORDER,
                        lightcolor=BORDER, darkcolor=BORDER, troughcolor=SURFACE)
        style.configure("TFrame", background=OFF_BLACK)
        style.configure("TLabel", background=OFF_BLACK, foreground=TEXT)
        style.configure("Header.TLabel", background=OFF_BLACK, foreground=TEXT,
                        font=("Helvetica Neue", 22, "bold"))
        style.configure("Status.TLabel", background=OFF_BLACK, foreground=MUTED)
        style.configure("TButton", background=SURFACE2, foreground=TEXT,
                        bordercolor=BORDER, focuscolor=ACCENT, padding=6)
        style.map("TButton",
                  background=[("active", SURFACE), ("disabled", OFF_BLACK)],
                  foreground=[("disabled", MUTED)],
                  bordercolor=[("active", ACCENT)])
        style.configure("Accent.TButton", background=ACCENT, foreground=OFF_BLACK,
                        font=("Helvetica Neue", 12, "bold"), padding=6)
        style.map("Accent.TButton",
                  background=[("active", ACCENT_DK), ("disabled", BORDER)],
                  foreground=[("disabled", MUTED)])
        style.configure("TEntry", fieldbackground=SURFACE2, foreground=TEXT,
                        insertcolor=ACCENT, bordercolor=BORDER, padding=4)
        style.configure("TCheckbutton", background=OFF_BLACK, foreground=TEXT)
        style.map("TCheckbutton", background=[("active", OFF_BLACK)],
                  indicatorcolor=[("selected", ACCENT)], foreground=[("active", ACCENT)])
        style.configure("TSpinbox", fieldbackground=SURFACE2, foreground=TEXT,
                        arrowcolor=ACCENT, bordercolor=BORDER, padding=3)
        style.configure("TCombobox", fieldbackground=SURFACE2, foreground=TEXT,
                        background=SURFACE2, arrowcolor=ACCENT, bordercolor=BORDER,
                        padding=3)
        style.map("TCombobox",
                  fieldbackground=[("readonly", SURFACE2)],
                  foreground=[("disabled", MUTED)],
                  bordercolor=[("focus", ACCENT)])
        # The dropdown list is a plain Tk Listbox — theme it via the option DB.
        self.root.option_add("*TCombobox*Listbox.background", SURFACE)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", OFF_BLACK)

    def _load_logo(self):
        """Build a PhotoImage of the batch-leapp icon. Prefers GUI_LOGO_DATA_URI,
        pre-rendered at header size (drawn 1:1, no upscaling). Falls back to the
        index logo (subsampled) if needed. Kept on self for Tk GC."""
        try:
            b64 = GUI_LOGO_DATA_URI.split(",", 1)[1]
            self._logo_img = tk.PhotoImage(data=b64)
            return self._logo_img
        except Exception:
            pass
        try:
            b64 = core.LEAPP_LOGO_DATA_URI.split(",", 1)[1]
            img = tk.PhotoImage(data=b64)
            factor = max(1, img.height() // 56)
            if factor > 1:
                img = img.subsample(factor, factor)
            self._logo_img = img
            return img
        except Exception:
            return None

    def _set_window_icon(self):
        """Show the batch-leapp icon in the title bar and taskbar instead of Tk's
        feather. A Mac takes it from the app bundle, so nothing is set there."""
        try:
            if sys.platform == "win32":
                icon = (sys.executable if getattr(sys, "frozen", False)
                        else Path(__file__).with_name("batch-leapp.ico"))
                self.root.iconbitmap(default=str(icon))
            elif sys.platform != "darwin" and getattr(self, "_logo_img", None):
                self.root.iconphoto(True, self._logo_img)
        except tk.TclError:
            pass                      # the feather stays; the app works the same

    # ---- layout ----------------------------------------------------------
    def _build(self):
        pad = {"padx": 8, "pady": 4}
        frm = ttk.Frame(self.root, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        header = ttk.Frame(frm)
        header.grid(row=0, column=0, columnspan=3, sticky="we", pady=(0, 12))
        logo = self._load_logo()
        if logo is not None:
            logo_lbl = tk.Label(header, image=logo, bg=OFF_BLACK)
            logo_lbl.pack(side="left", padx=(0, 12))
            self._make_link(logo_lbl, "https://leapps.org", "Open leapps.org ↗")
        titles = ttk.Frame(header)
        titles.pack(side="left", anchor="center")
        ttk.Label(titles, text="Batch LEAPP", style="Header.TLabel").pack(anchor="w")
        ttk.Label(titles, text="Run iLEAPP / ALEAPP / RLEAPP / VLEAPP / DLEAPP across a "
                              "folder of extractions", style="Status.TLabel").pack(anchor="w")

        self._path_row(frm, 1, "Input dir (extractions)", self.input_dir,
                       self._pick_indir, "input_dirs")
        self._path_row(frm, 2, "Output dir", self.output_dir,
                       self._pick_outdir, "output_dirs")
        self._path_row(frm, 3, "LEAPP tool", self.leapp,
                       self._pick_leapp, "leapp_tools")

        opts = ttk.Frame(frm)
        opts.grid(row=4, column=0, columnspan=3, sticky="we", **pad)
        ttk.Label(opts, text="Type").pack(side="left")
        ttk.Combobox(opts, textvariable=self.ftype, width=6,
                     values=("auto", "zip", "tar", "gz", "raw")).pack(side="left", padx=(4, 16))
        ttk.Label(opts, text="Parallel jobs").pack(side="left")
        ttk.Spinbox(opts, from_=1, to=64, width=4, textvariable=self.jobs).pack(
            side="left", padx=(4, 16))
        ttk.Checkbutton(opts, text="Skip existing", variable=self.skip_existing).pack(
            side="left", padx=6)
        ttk.Checkbutton(opts, text="SHA-256", variable=self.hashes).pack(
            side="left", padx=6)
        ttk.Checkbutton(opts, text="Dry run", variable=self.dry_run).pack(
            side="left", padx=6)

        extra = ttk.Frame(frm)
        extra.grid(row=5, column=0, columnspan=3, sticky="we", **pad)
        ttk.Label(extra, text="Extra LEAPP args").pack(side="left")
        ttk.Entry(extra, textvariable=self.extra).pack(
            side="left", fill="x", expand=True, padx=(8, 0))

        btns = ttk.Frame(frm)
        btns.grid(row=6, column=0, columnspan=3, sticky="we", **pad)
        self.run_btn = ttk.Button(btns, text="Run", command=self._start,
                                  style="Accent.TButton")
        self.run_btn.pack(side="left")
        self.stop_btn = ttk.Button(btns, text="Stop", command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=6)
        self.open_index_btn = ttk.Button(btns, text="Open report index",
                                         command=self._open_index, state="disabled")
        self.open_index_btn.pack(side="left", padx=6)
        self.open_out_btn = ttk.Button(btns, text="Open output folder",
                                       command=self._open_output, state="disabled")
        self.open_out_btn.pack(side="left", padx=6)
        self.status = ttk.Label(btns, text="Idle", style="Status.TLabel")
        self.status.pack(side="right")

        self.log = scrolledtext.ScrolledText(
            frm, height=18, wrap="none", font=("Menlo", 11),
            bg=SURFACE, fg=TEXT, insertbackground=ACCENT, borderwidth=0,
            highlightthickness=1, highlightbackground=BORDER,
            selectbackground=ACCENT_DK, selectforeground=OFF_BLACK)
        self.log.grid(row=7, column=0, columnspan=3, sticky="nsew", **pad)
        frm.rowconfigure(7, weight=1)
        self.log.tag_configure("ok", foreground=OK_GREEN)
        self.log.tag_configure("fail", foreground=FAIL_RED)
        self.log.tag_configure("muted", foreground=MUTED)
        self.log.tag_configure("accent", foreground=ACCENT)
        self.log.configure(state="disabled")

    def _path_row(self, frm, row, label, var, cmd, hist_key):
        ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        ttk.Entry(frm, textvariable=var).grid(row=row, column=1, sticky="we", pady=4)
        box = ttk.Frame(frm)
        box.grid(row=row, column=2, padx=8, sticky="e")
        ttk.Button(box, text="Browse…", command=cmd).pack(side="left")
        rb = ttk.Button(box, text="Recent ▾", width=9)
        rb.configure(command=lambda b=rb: self._show_recent(b, var, hist_key))
        rb.pack(side="left", padx=(4, 0))

    def _show_recent(self, button, var, key):
        menu = tk.Menu(self.root, tearoff=0, bg=SURFACE2, fg=TEXT,
                       activebackground=ACCENT, activeforeground=OFF_BLACK,
                       bd=0, relief="flat")
        paths = self.history.recent(key)
        if not paths:
            menu.add_command(label="(no recent items)", state="disabled")
        else:
            for p in paths:
                menu.add_command(label=p, command=lambda v=p: var.set(v))
            menu.add_separator()
            menu.add_command(label="Clear recent",
                             command=lambda: self.history.clear(key))
        menu.post(button.winfo_rootx(),
                  button.winfo_rooty() + button.winfo_height())

    # ---- pickers ---------------------------------------------------------
    def _pick_indir(self):
        d = filedialog.askdirectory(title="Input directory of extractions")
        if d:
            self.input_dir.set(d)

    def _pick_outdir(self):
        d = filedialog.askdirectory(title="Output directory for reports")
        if d:
            self.output_dir.set(d)

    def _pick_leapp(self):
        # On macOS a `filetypes` filter makes the open panel treat .app bundles
        # as folders you navigate INTO instead of selecting — so omit it there
        # and let packages be chosen as files.
        kw = {}
        if sys.platform != "darwin":
            kw["filetypes"] = [("LEAPP tool", "*.py *.exe *.app *"),
                               ("All files", "*")]
        f = filedialog.askopenfilename(
            title="LEAPP script, binary, or .app", **kw)
        if not f:
            return
        p = Path(f)
        # If they navigated inside a .app bundle, snap back to the bundle root.
        for cand in (p, *p.parents):
            if cand.suffix.lower() == ".app":
                p = cand
                break
        if core.is_gui_build(p):
            messagebox.showerror(
                "GUI build selected",
                f"'{p.name}' is the older interactive GUI build and can't be "
                f"used for batch processing.\n\nChoose a current LEAPP release "
                f"(its app runs from the command line too), a CLI binary, or "
                f"the ileapp.py / aleapp.py script from the tool's source "
                f"folder.")
            return
        self.leapp.set(str(p))

    # ---- run / stop ------------------------------------------------------
    def _start(self):
        if self.worker and self.worker.is_alive():
            return
        if not self.input_dir.get() or not self.output_dir.get():
            messagebox.showerror("Missing path", "Choose an input and output directory.")
            return
        if not self.dry_run.get() and not self.leapp.get():
            messagebox.showerror("Missing LEAPP tool",
                                 "Choose a LEAPP script, binary, or .app.")
            return
        if self.leapp.get() and core.is_gui_build(Path(self.leapp.get())):
            messagebox.showerror(
                "GUI build selected",
                f"'{Path(self.leapp.get()).name}' is the older interactive GUI "
                f"build and can't be used for batch processing.\n\nChoose a "
                f"current LEAPP release, a CLI binary, or the tool's .py script.")
            return

        # Remember the paths that were actually used, most-recent first.
        self.history.add("input_dirs", self.input_dir.get())
        self.history.add("output_dirs", self.output_dir.get())
        self.history.add("leapp_tools", self.leapp.get())

        self._clear_log()
        self.stop_event.clear()
        self.last_index = self.last_output = None
        self.run_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.open_index_btn.configure(state="disabled")
        self.open_out_btn.configure(state="disabled")
        self.status.configure(text="Running…")

        try:
            extra_args = shlex.split(self.extra.get())
        except ValueError as ex:
            self.run_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            self.status.configure(text="Idle")
            messagebox.showerror("Bad extra args",
                                 f"Could not parse the Extra LEAPP args:\n{ex}")
            return

        opts = dict(
            input_dir=self.input_dir.get(), output_dir=self.output_dir.get(),
            leapp=self.leapp.get() or "ileapp.py", type=self.ftype.get() or "auto",
            jobs=max(1, self.jobs.get()), skip_existing=self.skip_existing.get(),
            dry_run=self.dry_run.get(), hashes=self.hashes.get(),
            extra_args=extra_args,
        )
        self.worker = threading.Thread(target=self._run_worker, args=(opts,), daemon=True)
        self.worker.start()

    def _run_worker(self, opts):
        try:
            result = core.run_batch(
                opts["input_dir"], opts["output_dir"], opts["leapp"],
                type=opts["type"], jobs=opts["jobs"],
                skip_existing=opts["skip_existing"], dry_run=opts["dry_run"],
                hashes=opts["hashes"], extra_args=opts["extra_args"],
                capture=True,                      # never spray to stdout
                log=lambda s: self.q.put(s),
                should_stop=self.stop_event.is_set,
            )
            self.q.put((DONE, result, None))
        except core.BatchError as ex:
            self.q.put((DONE, None, str(ex)))
        except Exception as ex:                    # surface unexpected errors
            self.q.put((DONE, None, f"Unexpected error: {ex}"))

    def _stop(self):
        self.stop_event.set()
        self.status.configure(text="Stopping…")
        self._append("\n[stop requested — terminating running LEAPP jobs]\n")

    def _on_close(self):
        """Don't leave LEAPP processes orphaned when the window is closed."""
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno(
                    "Quit Batch LEAPP",
                    "A batch is still running.\n\nStop the running LEAPP jobs "
                    "and quit?"):
                return
            self.stop_event.set()
            self.status.configure(text="Stopping…")
            self._await_close()
        else:
            self.root.destroy()

    def _await_close(self, tries=0):
        # Let the worker terminate its child processes, then close (cap ~12s).
        if self.worker and self.worker.is_alive() and tries < 60:
            self.root.after(200, lambda: self._await_close(tries + 1))
        else:
            self.root.destroy()

    # ---- queue pump (runs on the Tk main thread) -------------------------
    def _drain(self):
        try:
            while True:
                item = self.q.get_nowait()
                if isinstance(item, tuple) and item and item[0] == DONE:
                    self._finish(item[1], item[2])
                else:
                    self._append(item + "\n")
        except queue.Empty:
            pass
        self.root.after(100, self._drain)

    def _finish(self, result, error):
        self.run_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        if error:
            self.status.configure(text="Error")
            messagebox.showerror("Batch LEAPP", error)
            return
        self.last_index = result.get("index")
        self.last_output = Path(self.output_dir.get()).expanduser()
        n_inv = len(result.get("invalid", []))
        inv = f", {n_inv} invalid" if n_inv else ""
        self.status.configure(
            text=f"Done — {len(result['ok'])} ok{core.flagged_counts(result)}, {len(result['failed'])} "
                 f"failed{inv}, {len(result['skipped'])} skipped")
        if self.last_index:
            self.open_index_btn.configure(state="normal")
        if self.last_output and self.last_output.is_dir():
            self.open_out_btn.configure(state="normal")

    # ---- helpers ---------------------------------------------------------
    def _open_index(self):
        if self.last_index:
            webbrowser.open_new_tab(Path(self.last_index).as_uri())

    def _open_output(self):
        if self.last_output:
            open_path(self.last_output)

    def _make_link(self, widget, url, tip):
        """Turn a widget into a clickable link: link cursor, click opens the URL,
        and a small tooltip on hover so it's obviously clickable."""
        widget.configure(cursor=LINK_CURSOR)
        widget.bind("<Button-1>", lambda _e: webbrowser.open_new_tab(url))
        widget.bind("<Enter>", lambda _e: self._show_tip(widget, tip))
        widget.bind("<Leave>", lambda _e: self._hide_tip())

    def _show_tip(self, widget, text):
        self._hide_tip()
        tip = tk.Toplevel(self.root)
        tip.wm_overrideredirect(True)
        tip.wm_geometry(f"+{widget.winfo_rootx() + 12}"
                        f"+{widget.winfo_rooty() + widget.winfo_height() + 4}")
        tk.Label(tip, text=text, bg=SURFACE2, fg=ACCENT, padx=8, pady=3,
                 bd=1, relief="solid", font=("Helvetica Neue", 10)).pack()
        self._tip = tip

    def _hide_tip(self):
        tip = getattr(self, "_tip", None)
        if tip is not None:
            tip.destroy()
            self._tip = None

    @staticmethod
    def _line_tag(text):
        up = text.upper()
        s = text.strip()
        # Summary/separator lines mention "failed" even on a clean run — keep
        # them neutral so a successful batch doesn't look like a failure.
        if s.startswith("Done.") or s.startswith("===") or s.startswith("Finished:") \
                or s.startswith("Started:") or s.startswith("Elapsed:"):
            return "muted"
        if any(k in up for k in ("FAIL", "ERROR", "TIMEOUT", "INCOMPLETE")):
            return "fail"
        if " OK " in up or up.strip().startswith("OK"):
            return "ok"
        if ("START" in up or "HEARTBEAT" in up
                or "still running" in text or "STILL RUNNING" in up):
            return "muted"
        return ""

    def _append(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text, self._line_tag(text))
        self.log.see("end")
        self.log.configure(state="disabled")

    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")


def main():
    root = tk.Tk()
    BatchLeappGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
