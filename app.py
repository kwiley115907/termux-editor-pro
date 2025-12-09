from __future__ import annotations
import sys, argparse, asyncio, os
from pathlib import Path
from typing import Optional

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Header, Footer, DirectoryTree, TextArea, Button, Static
from textual import on
from textual.events import MouseDown, MouseMove, MouseUp, Click

import lic

APP_NAME = "Termux Editor Pro"
HOME = Path(os.environ.get("HOME", str(Path("~").expanduser())))

EXT_TO_LANG = {
    ".py":"python",".js":"js",".ts":"ts",".jsx":"js",".tsx":"ts",".json":"json",
    ".html":"html",".css":"css",".md":"markdown",".sh":"bash",".c":"c",".cpp":"cpp",".h":"c",
    ".java":"java",".kt":"kotlin",".rs":"rust",".go":"go",".yml":"yaml",".yaml":"yaml",".toml":"toml",
}
def lang_for(path: Path) -> str:
    return EXT_TO_LANG.get(path.suffix.lower(), "text")

# ---------- Console (safe, buffered) ----------
class Console(Static):
    DEFAULT_CSS = "Console {height: 12; border-top: solid gray;}"
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._buf: str = ""
    def append(self, text: str) -> None:
        self._buf += text
        if len(self._buf) > 200_000:
            self._buf = self._buf[-150_000:]
        self.update(self._buf)

# ---------- Dividers ----------
class VDivider(Static):
    """Vertical divider (sidebar <-> editors), thicker for finger taps."""
    DEFAULT_CSS = "VDivider {width: 3; border-right: solid gray; content-align: center middle;}"
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dragging = False
        self._last_x = 0
    def on_mouse_down(self, e: MouseDown) -> None:
        self.dragging = True; self.capture_mouse(); self._last_x = e.x
    def on_mouse_up(self, e: MouseUp) -> None:
        self.dragging = False; self.release_mouse()
    def on_mouse_move(self, e: MouseMove) -> None:
        if not self.dragging: return
        dx = e.x - self._last_x; self._last_x = e.x
        app: TermuxEditor = self.app  # type: ignore
        app.adjust_sidebar(dx)
    def on_click(self, e: Click) -> None:
        if e.num_clicks >= 2:
            app: TermuxEditor = self.app  # type: ignore
            app.toggle_sidebar()

class HDivider(Static):
    """Horizontal divider (TOP <-> BOTTOM editors), thicker for finger taps."""
    DEFAULT_CSS = "HDivider {height: 2; border-top: solid gray; border-bottom: solid gray; content-align: center middle;}"
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dragging = False
        self._last_y = 0
    def on_mouse_down(self, e: MouseDown) -> None:
        self.dragging = True; self.capture_mouse(); self._last_y = e.y
    def on_mouse_up(self, e: MouseUp) -> None:
        self.dragging = False; self.release_mouse()
    def on_mouse_move(self, e: MouseMove) -> None:
        if not self.dragging: return
        dy = e.y - self._last_y; self._last_y = e.y
        app: TermuxEditor = self.app  # type: ignore
        app.adjust_editor_split_vertical(dy)
    def on_click(self, e: Click) -> None:
        if e.num_clicks >= 2:
            app: TermuxEditor = self.app  # type: ignore
            app.toggle_bottom_editor()

# ---------- Main App ----------
class TermuxEditor(App):
    CSS = """
    Screen { layout: vertical; }
    #top { height: 1fr; }
    #mainrow { height: 1fr; }
    #sidebar { width: 32; border-right: solid gray; }
    #toolbar { height: 3; border-top: solid gray; content-align: left middle; }
    #editors { height: 1fr; }
    .pane { border: none; }
    Button { margin: 0 1; }
    """

    BINDINGS = [
        ("ctrl+s", "save", "Save"),
        ("ctrl+o", "focus_tree", "Files"),
        ("ctrl+r", "run_cmd", "Run"),
        ("ctrl+f", "find", "Find"),
        ("ctrl+g", "goto_line", "Go to"),
        ("f6", "split_bottom", "Split ▼ (Pro)"),
        ("shift+f6", "close_split", "Close Split (Pro)"),
        ("f7", "open_bottom", "Open Bottom… (Pro)"),
        ("alt+up", "shrink_bottom", "▲ split"),
        ("alt+down", "grow_bottom", "▼ split"),
        ("alt+[", "shrink_sidebar", "Sidebar ◀"),
        ("alt+]", "grow_sidebar", "Sidebar ▶"),
        ("ctrl+q", "quit", "Quit"),
        ("f1", "help", "Help"),
    ]

    def __init__(self, is_pro: bool = False):
        super().__init__()
        self.is_pro = is_pro
        self.current_file: Optional[Path] = None
        self.bottom_file: Optional[Path] = None
        self.split = False
        self.sidebar_width = 32
        self.top_fr = 1.0
        self.bottom_fr = 1.0

    def compose(self) -> ComposeResult:
        title = f"{APP_NAME}{' [PRO]' if self.is_pro else ''}"
        yield Header(show_clock=True, name=title)

        with Vertical(id="top"):
            # Row: sidebar | divider | editors
            with Horizontal(id="mainrow"):
                yield DirectoryTree(str(HOME), id="sidebar")
                yield VDivider(id="divider_side")
                with Vertical(id="editors"):
                    with Vertical(id="pane_top"):
                        yield TextArea(id="editor_left", language="text", classes="pane")
                    yield HDivider(id="divider_edit")
                    with Vertical(id="pane_bottom"):
                        yield TextArea(id="editor_right", language="text", classes="pane")
            # Row: toolbar (below editors)
            with Horizontal(id="toolbar"):
                yield Button("Save", id="btn_save")
                yield Button("Reload", id="btn_reload")
                yield Button("Run", id="btn_run")
                yield Button("New file", id="btn_new")
                yield Button("Sidebar ◀", id="btn_side_shrink")
                yield Button("Sidebar ▶", id="btn_side_grow")
                if self.is_pro:
                    yield Button("Split ▼", id="btn_split")
                    yield Button("Open Bottom…", id="btn_open_bottom")
                    yield Button("▲", id="btn_split_shrink")
                    yield Button("▼", id="btn_split_grow")
                    yield Button("Save Bottom As", id="btn_save_right")
                    yield Button("Close Split", id="btn_close_split")

        console = Console(id="bottom")
        console.append("[console] ready.\n")
        yield console
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#sidebar", DirectoryTree).styles.width = self.sidebar_width
        self._apply_editor_fr()
        if not (self.is_pro and self.split):
            self._hide_bottom()

    # ---------- Layout helpers ----------
    def _apply_editor_fr(self) -> None:
        pane_top = self.query_one("#pane_top", Vertical)
        pane_bottom = self.query_one("#pane_bottom", Vertical)
        tf = max(self.top_fr, 0.0)
        bf = max(self.bottom_fr, 0.0)
        pane_top.styles.height = f"{tf:.3f}fr"
        pane_bottom.styles.height = f"{bf:.3f}fr"

    def _hide_bottom(self) -> None:
        self.split = False
        self.bottom_file = None
        self.bottom_fr = 0.0
        self.query_one("#pane_bottom", Vertical).styles.display = "none"
        self.query_one("#divider_edit", HDivider).styles.display = "none"
        self.top_fr = 1.0
        self._apply_editor_fr()

    def _show_bottom(self) -> None:
        self.split = True
        self.query_one("#pane_bottom", Vertical).styles.display = ""
        self.query_one("#divider_edit", HDivider).styles.display = ""
        if self.bottom_fr <= 0.0:
            self.bottom_fr = 1.0
        if self.top_fr <= 0.0:
            self.top_fr = 1.0
        self._apply_editor_fr()

    def toggle_bottom_editor(self) -> None:
        if not self.is_pro:
            self.logc("[pro] Activate to use split.\n"); return
        if self.split:
            self._hide_bottom()
            self.logc("[pro] Bottom editor hidden.\n")
        else:
            self._show_bottom()
            top = self.query_one("#editor_left", TextArea)
            bottom = self.query_one("#editor_right", TextArea)
            bottom.load_text(top.text)
            self.logc("[pro] Bottom editor shown.\n")

    def adjust_editor_split_vertical(self, dy: int) -> None:
        if not (self.is_pro and (self.split or self.query_one("#pane_bottom", Vertical).styles.display != "none")):
            return
        step = 0.1 * (1 if dy > 0 else -1)
        steps = max(1, abs(dy))
        for _ in range(int(steps)):
            self.bottom_fr += step
            self.top_fr    -= step
        if self.bottom_fr < 0.05:
            self._hide_bottom()
            self.logc("[pro] Bottom editor collapsed.\n")
        elif self.top_fr < 0.05:
            self.top_fr = 0.2
        self._apply_editor_fr()

    def toggle_sidebar(self) -> None:
        side = self.query_one("#sidebar", DirectoryTree)
        if side.styles.display == "none":
            side.styles.display = ""
            side.styles.width = self.sidebar_width or 24
            self.logc("Sidebar shown.\n")
        else:
            self.sidebar_width = int(getattr(side.styles, "width", 32) or 32)
            side.styles.display = "none"
            self.logc("Sidebar hidden.\n")

    def adjust_sidebar(self, dx: int) -> None:
        side = self.query_one("#sidebar", DirectoryTree)
        if side.styles.display == "none":
            return
        w = int(getattr(side.styles, "width", self.sidebar_width) or self.sidebar_width)
        w = max(0, w + dx)
        side.styles.width = w
        self.sidebar_width = w
        if w <= 1:
            side.styles.display = "none"
            self.logc("Sidebar collapsed.\n")

    # ---------- Actions ----------
    def action_save(self) -> None:
        self._save_current()

    def action_focus_tree(self) -> None:
        side = self.query_one("#sidebar", DirectoryTree)
        side.styles.display = ""; side.focus()

    async def action_run_cmd(self) -> None:
        await self._prompt_and_run()

    async def action_find(self) -> None:
        q = await self.ask("Find text:")
        if q:
            self.query_one("#editor_left", TextArea).search_forwards(q)

    async def action_goto_line(self) -> None:
        s = await self.ask("Go to line number:")
        if s and s.isdigit():
            self.query_one("#editor_left", TextArea).move_cursor(row=max(1,int(s))-1, column=0, animate=False)

    def action_help(self) -> None:
        self.logc("Keys: Ctrl+O files | Ctrl+S save | Ctrl+R run | Ctrl+F find | Ctrl+G goto | F6 split ▼ (Pro) | F7 open bottom (Pro) | ▲/▼ buttons or Alt+Up/Down resize split | Sidebar ◀/▶ or Alt+[ / Alt+] resize sidebar | Shift+F6 close split | Ctrl+Q quit\n")

    def action_split_bottom(self) -> None:
        if not self.is_pro:
            self.logc("[pro] Activate to use split.\n"); return
        if self.split:
            return
        self._show_bottom()
        top = self.query_one("#editor_left", TextArea)
        bottom = self.query_one("#editor_right", TextArea)
        bottom.load_text(top.text)
        self.logc("[pro] Split opened.\n")

    def action_close_split(self) -> None:
        if not self.is_pro or not self.split:
            return
        self._hide_bottom()
        self.logc("[pro] Split closed.\n")

    async def action_open_bottom(self) -> None:
        if not self.is_pro:
            self.logc("[pro] Activate to use Open Bottom.\n"); return
        if not self.split:
            self.action_split_bottom()
        base = str(self.current_file.parent if self.current_file else HOME)
        path_str = await self.ask(f"Open BOTTOM file (path) [base: {base}]:")
        if not path_str:
            return
        path = Path(path_str)
        if not path.is_absolute():
            path = (Path(base) / path_str).resolve()
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            self.logc(f"[err] open-bottom {path}: {e}\n")
            return
        bottom = self.query_one("#editor_right", TextArea)
        bottom.load_text(content)
        bottom.language = lang_for(path)
        self.bottom_file = path
        self.logc(f"[pro] Bottom editor opened: {path}\n")

    # keyboard fallbacks for resizing
    def action_shrink_bottom(self) -> None:
        self.adjust_editor_split_vertical(-1)
    def action_grow_bottom(self) -> None:
        self.adjust_editor_split_vertical(1)
    def action_shrink_sidebar(self) -> None:
        self.adjust_sidebar(-2)
    def action_grow_sidebar(self) -> None:
        self.adjust_sidebar(2)

    # ---------- Toolbar button events (decorators must be on their own line) ----------
    @on(Button.Pressed, "#btn_save")
    def _ev_save(self) -> None:
        self._save_current()

    @on(Button.Pressed, "#btn_run")
    async def _ev_run(self) -> None:
        await self._prompt_and_run()

    @on(Button.Pressed, "#btn_new")
    async def _ev_new(self) -> None:
        await self._new_file()

    @on(Button.Pressed, "#btn_reload")
    def _ev_reload(self) -> None:
        self._reload_current()

    @on(Button.Pressed, "#btn_split")
    def _ev_split(self) -> None:
        self.action_split_bottom()

    @on(Button.Pressed, "#btn_close_split")
    def _ev_close(self) -> None:
        self.action_close_split()

    @on(Button.Pressed, "#btn_open_bottom")
    async def _ev_openb(self) -> None:
        await self.action_open_bottom()

    @on(Button.Pressed, "#btn_split_shrink")
    def _ev_shrink(self) -> None:
        self.action_shrink_bottom()

    @on(Button.Pressed, "#btn_split_grow")
    def _ev_grow(self) -> None:
        self.action_grow_bottom()

    @on(Button.Pressed, "#btn_side_shrink")
    def _ev_sls(self) -> None:
        self.action_shrink_sidebar()

    @on(Button.Pressed, "#btn_side_grow")
    def _ev_slg(self) -> None:
        self.action_grow_sidebar()

    # ---------- File tree ----------
    @on(DirectoryTree.FileSelected)
    def on_file_selected(self, event: DirectoryTree.FileSelected) -> None:
        path = Path(event.path)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            self.logc(f"[err] open {path}: {e}\n"); return
        self.current_file = path
        top = self.query_one("#editor_left", TextArea)
        top.load_text(text); top.language = lang_for(path)
        self.logc(f"Opened {path}\n")

    # ---------- helpers ----------
    def logc(self, text: str) -> None:
        self.query_one(Console).append(text)

    def _save_current(self) -> None:
        top = self.query_one("#editor_left", TextArea)
        if not self.current_file:
            name = self.run_worker(self.ask("Save as (absolute or relative to $HOME):"), exclusive=True).result()
            if not name: return
            path = (HOME / name).expanduser().resolve() if not name.startswith("/") else Path(name).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            self.current_file = path
            top.language = lang_for(path)
        try:
            self.current_file.write_text(top.text, encoding="utf-8")
            self.logc(f"Saved {self.current_file}\n")
        except Exception as e:
            self.logc(f"[err] save: {e}\n")

    async def _new_file(self) -> None:
        name = await self.ask("New file relative to current dir (e.g., src/main.py):")
        if not name: return
        base_dir = self.current_file.parent if self.current_file else HOME
        new_path = (base_dir / name).resolve()
        new_path.parent.mkdir(parents=True, exist_ok=True)
        new_path.write_text("", encoding="utf-8")
        self.logc(f"Created {new_path}\n")
        self.current_file = new_path
        top = self.query_one("#editor_left", TextArea); top.load_text(""); top.language = lang_for(new_path)

    def _reload_current(self) -> None:
        if not self.current_file:
            self.logc("No file to reload.\n"); return
        try:
            text = self.current_file.read_text(encoding="utf-8", errors="replace")
            self.query_one("#editor_left", TextArea).load_text(text)
            self.logc(f"Reloaded {self.current_file}\n")
        except Exception as e:
            self.logc(f"[err] reload: {e}\n")

    async def _prompt_and_run(self) -> None:
        cwd = str(self.current_file.parent if self.current_file else HOME)
        default_cmd = "ls -la"
        cmd = await self.ask(f"Run command in [{cwd}]:", default=default_cmd)
        if not cmd: return
        await self._run_command(cmd, cwd)

    async def _run_command(self, cmd: str, cwd: str) -> None:
        self.logc(f"$ {cmd}\n")
        try:
            proc = await asyncio.create_subprocess_exec(
                "/data/data/com.termux/files/usr/bin/bash", "-lc", cmd,
                cwd=cwd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            out, err = await proc.communicate()
            if out: self.logc(out.decode(errors="replace"))
            if err: self.logc("[err] " + err.decode(errors="replace"))
            self.logc(f"(exit {proc.returncode})\n")
        except FileNotFoundError:
            proc = await asyncio.create_subprocess_shell(cmd, cwd=cwd,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            out, err = await proc.communicate()
            if out: self.logc(out.decode(errors="replace"))
            if err: self.logc("[err] " + err.decode(errors="replace"))
            self.logc(f"(exit {proc.returncode})\n")
        except Exception as e:
            self.logc(f"[err] run: {e}\n")

# ------------- CLI --------------
def parse_args(argv):
    import argparse as _argparse
    ap = _argparse.ArgumentParser()
    ap.add_argument("--activate", help="Activate Pro with a base64 license blob (paste your blob string)")
    return ap.parse_args(argv)

def main():
    args = parse_args(sys.argv[1:])
    if args.activate:
        ok, msg = lic.verify_license_blob(args.activate)
        print(msg)
        sys.exit(0 if ok else 1)
    is_pro = lic.has_pro()
    TermuxEditor(is_pro=is_pro).run()

if __name__ == "__main__":
    main()
