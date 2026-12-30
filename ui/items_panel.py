"""Shared Items editor panel — bags, mass level, import/export."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from pathlib import Path
from typing import Callable

from engines import item_io

P = {
    "bg": "#050910",
    "panel": "#0a1220",
    "panel2": "#101c2e",
    "card": "#142033",
    "border": "#243752",
    "text": "#e8f6fb",
    "muted": "#7f97ad",
    "cyan": "#00f3ff",
    "pink": "#ff00c8",
    "ink": "#041018",
    "ok": "#7dffb8",
}


class ItemsPanel(tk.Frame):
    def __init__(
        self,
        parent,
        *,
        on_ops: Callable[[dict], None],
        get_context: Callable[[], dict],
        palette: dict | None = None,
    ):
        pal = palette or P
        super().__init__(parent, bg=pal["panel"])
        self.pal = pal
        self.on_ops = on_ops
        self.get_context = get_context
        self.items: list[dict] = []
        self.bag = tk.StringVar(value="backpack")
        self.filter_var = tk.StringVar()
        self._build()

    def _btn(self, parent, text, cmd, *, kind="ghost"):
        pal = self.pal
        if kind == "cyan":
            bg, fg, abg = pal["cyan"], pal["ink"], "#7ef9ff"
        elif kind == "pink":
            bg, fg, abg = pal["pink"], "#fff", "#ff4ec8"
        else:
            bg, fg, abg = pal["card"], pal["text"], pal["panel2"]
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground=abg,
            relief="flat",
            bd=0,
            padx=10,
            pady=5,
            font=("Segoe UI Semibold", 9),
            cursor="hand2",
        )

    def _build(self):
        pal = self.pal
        top = tk.Frame(self, bg=pal["panel"])
        top.pack(fill="x", padx=8, pady=(8, 4))
        tk.Label(top, text="Bag", bg=pal["panel"], fg=pal["muted"], font=("Segoe UI", 9)).pack(side="left")
        self.bag_bar = tk.Frame(top, bg=pal["panel"])
        self.bag_bar.pack(side="left", padx=8)
        self._bag_btns: dict[str, tk.Button] = {}

        tools = tk.Frame(self, bg=pal["panel"])
        tools.pack(fill="x", padx=8, pady=4)
        for text, cmd, kind in [
            ("Add code", self.add_code, "cyan"),
            ("Remove", self.remove_selected, "pink"),
            ("Set level…", self.set_level_selected, "ghost"),
            ("Mass level…", self.mass_level, "ghost"),
            ("Match char level", self.match_level, "ghost"),
            ("Mass mayhem…", self.mass_mayhem, "ghost"),
            ("Import…", self.import_file, "ghost"),
            ("Export…", self.export_file, "ghost"),
        ]:
            self._btn(tools, text, cmd, kind=kind).pack(side="left", padx=2)

        filt = tk.Frame(self, bg=pal["panel"])
        filt.pack(fill="x", padx=8, pady=4)
        tk.Label(filt, text="Filter", bg=pal["panel"], fg=pal["muted"], font=("Segoe UI", 9)).pack(side="left")
        e = tk.Entry(
            filt,
            textvariable=self.filter_var,
            bg=pal["card"],
            fg=pal["text"],
            insertbackground=pal["cyan"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=pal["border"],
        )
        e.pack(side="left", fill="x", expand=True, padx=8, ipady=3)
        e.bind("<KeyRelease>", lambda *_: self._render_list())

        body = tk.Frame(self, bg=pal["panel"])
        body.pack(fill="both", expand=True, padx=8, pady=4)
        self.listbox = tk.Listbox(
            body,
            bg=pal["card"],
            fg=pal["text"],
            selectbackground=pal["pink"],
            selectforeground="#fff",
            font=("Consolas", 9),
            relief="flat",
            highlightthickness=1,
            highlightbackground=pal["border"],
            activestyle="none",
            selectmode="extended",
        )
        self.listbox.pack(side="left", fill="both", expand=True)
        sb = tk.Scrollbar(body, command=self.listbox.yview)
        sb.pack(side="right", fill="y")
        self.listbox.configure(yscrollcommand=sb.set)

        self.inspector = tk.Text(
            self,
            height=5,
            bg=pal["panel2"],
            fg=pal["muted"],
            relief="flat",
            font=("Consolas", 9),
            wrap="word",
        )
        self.inspector.pack(fill="x", padx=8, pady=(0, 8))
        self.listbox.bind("<<ListboxSelect>>", self._on_select)
        self.count_var = tk.StringVar(value="0 items")
        tk.Label(self, textvariable=self.count_var, bg=pal["panel"], fg=pal["cyan"], font=("Segoe UI", 8)).pack(
            anchor="w", padx=10, pady=(0, 6)
        )

    def set_bags(self, bags: list[str], *, prefer: str | None = None):
        for w in self.bag_bar.winfo_children():
            w.destroy()
        self._bag_btns.clear()
        if not bags:
            bags = ["backpack"]
        for b in bags:
            btn = self._btn(self.bag_bar, b.replace("_", " ").title(), lambda bag=b: self._select_bag(bag))
            btn.pack(side="left", padx=2)
            self._bag_btns[b] = btn
        if prefer and prefer in bags:
            self._select_bag(prefer)
        elif self.bag.get() in bags:
            self._select_bag(self.bag.get())
        else:
            self._select_bag(bags[0])

    def _select_bag(self, bag: str):
        self.bag.set(bag)
        pal = self.pal
        for name, btn in self._bag_btns.items():
            on = name == bag
            btn.configure(bg=pal["cyan"] if on else pal["card"], fg=pal["ink"] if on else pal["text"])
        self._render_list()

    def set_items(self, items: list[dict]):
        self.items = list(items or [])
        self._render_list()

    def _visible(self) -> list[dict]:
        bag = self.bag.get()
        q = self.filter_var.get().strip().lower()
        rows = []
        for it in self.items:
            ib = str(it.get("bag") or "backpack")
            if ib in ("bank_inventory_list",):
                ib = "bank"
            if ib in ("lost_loot_inventory_list",):
                ib = "lost_loot"
            if ib in ("inventory_items",):
                ib = "backpack"
            if bag and ib != bag and not (bag == "backpack" and ib in ("backpack", "item", "weapon")):
                # BL1 uses backpack for both
                if not (bag == "backpack" and ib == "backpack"):
                    if ib != bag:
                        continue
            blob = f"{it.get('label','')} {it.get('serial','')} {it.get('code','')}".lower()
            if q and q not in blob:
                continue
            rows.append(it)
        return rows

    def _render_list(self):
        self.listbox.delete(0, "end")
        rows = self._visible()
        for it in rows:
            lvl = it.get("level")
            lvl_s = f"Lv{lvl}" if lvl is not None else "  — "
            label = it.get("label") or ""
            serial = str(it.get("code") or it.get("serial") or "")[:70]
            self.listbox.insert("end", f"#{it.get('index','?'):<4} {lvl_s:<6} {label:<18} {serial}")
        self.count_var.set(f"{len(rows)} shown · {len(self.items)} total")

    def _on_select(self, _evt=None):
        self.inspector.delete("1.0", "end")
        rows = self._visible()
        sel = self.listbox.curselection()
        if not sel:
            return
        it = rows[sel[0]]
        lines = [f"{k}: {v}" for k, v in it.items()]
        self.inspector.insert("end", "\n".join(lines))

    def _selected_items(self) -> list[dict]:
        rows = self._visible()
        return [rows[i] for i in self.listbox.curselection() if i < len(rows)]

    def add_code(self):
        code = simpledialog.askstring("Add item", "Paste item code / serial:")
        if not code or not code.strip():
            return
        self.on_ops({"add": code.strip(), "bag": self.bag.get()})

    def remove_selected(self):
        sel = self._selected_items()
        if not sel:
            messagebox.showinfo("Items", "Select one or more items.")
            return
        idxs = [int(it.get("index", 0)) for it in sel]
        self.on_ops({"remove_indexes": idxs, "bag": self.bag.get()})

    def set_level_selected(self):
        sel = self._selected_items()
        if not sel:
            messagebox.showinfo("Items", "Select items first.")
            return
        lvl = simpledialog.askinteger("Set level", "Item level:", minvalue=1, maxvalue=100)
        if lvl is None:
            return
        self.on_ops({"set_level": lvl, "indexes": [it.get("index") for it in sel], "bag": self.bag.get()})

    def mass_level(self):
        lvl = simpledialog.askinteger("Mass level", "Set ALL items in this bag to level:", minvalue=1, maxvalue=100)
        if lvl is None:
            return
        self.on_ops({"mass_level": lvl, "bag": self.bag.get()})

    def match_level(self):
        self.on_ops({"match_character_level": True, "bag": self.bag.get()})

    def mass_mayhem(self):
        lvl = simpledialog.askinteger("Mass mayhem", "Mayhem / chaos level (0–10):", minvalue=0, maxvalue=10)
        if lvl is None:
            return
        self.on_ops({"mass_mayhem": lvl, "bag": self.bag.get()})

    def import_file(self):
        path = filedialog.askopenfilename(
            title="Import items",
            filetypes=[("Item lists", "*.txt;*.csv;*.xml"), ("Text", "*.txt"), ("CSV", "*.csv"), ("XML", "*.xml"), ("All", "*.*")],
        )
        if not path:
            return
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        imported = item_io.parse_auto(text, filename=path, default_bag=self.bag.get())
        if not imported:
            messagebox.showinfo("Items", "No items found in file.")
            return
        self.on_ops(
            {
                "import_items": [{"code": i.code, "bag": i.bag or self.bag.get(), "level": i.level} for i in imported],
                "bag": self.bag.get(),
            }
        )

    def export_file(self):
        ctx = self.get_context()
        items = self._visible() or self.items
        if not items:
            messagebox.showinfo("Items", "Nothing to export.")
            return
        path = filedialog.asksaveasfilename(
            title="Export items",
            defaultextension=".txt",
            filetypes=[("Text", "*.txt"), ("CSV", "*.csv"), ("XML", "*.xml")],
        )
        if not path:
            return
        low = path.lower()
        if low.endswith(".csv"):
            body = item_io.export_csv(items)
        elif low.endswith(".xml"):
            body = item_io.export_xml(items)
        else:
            body = item_io.export_txt(items)
        Path(path).write_text(body, encoding="utf-8")
        messagebox.showinfo("Items", f"Exported {len(items)} item(s).\n{path}")
