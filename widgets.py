# -*- coding: utf-8 -*-
"""Paylaşılan küçük yardımcılar: biçimlendirme ve Treeview kurucuları."""
from math import isfinite
from tkinter import ttk

import sources


def fmt(v, nd=2):
    try:
        if v is None or v == "":
            return ""
        return f"{float(v):.{nd}f}"
    except (TypeError, ValueError):
        return str(v or "")


def pct(v, nd=1):
    return "–" if v is None else f"{v:.{nd}f}%"


def league_label(code):
    info = sources.MIRROR_LEAGUES.get(code)
    return f"{info[0]} ({code})" if info else code


def export_rows(table, filename):
    import csv
    def safe(value):
        text=str(value)
        return "'"+text if text.lstrip().startswith(("=", "+", "-", "@")) else text
    with open(filename,"w",encoding="utf-8-sig",newline="") as file:
        writer=csv.writer(file,delimiter=";")
        writer.writerow([table.heading(c,"text") for c in table["columns"]])
        for item in table.get_children():
            writer.writerow([safe(v) for v in table.item(item,"values")])


def add_tree(parent, columns, height=18):
    """columns: [(key, başlık, genişlik, hizalama), ...] -> (frame, treeview)"""
    frame = ttk.Frame(parent)
    yscroll = ttk.Scrollbar(frame, orient="vertical")
    xscroll = ttk.Scrollbar(frame, orient="horizontal")
    keys = [c[0] for c in columns]
    tv = ttk.Treeview(frame, columns=keys, show="headings", height=height,
                      yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
    for key, title, width, anchor in columns:
        tv.heading(key, text=title)
        tv.column(key, width=width, anchor=anchor, stretch=anchor == "w")
    yscroll.configure(command=tv.yview)
    xscroll.configure(command=tv.xview)
    tv.grid(row=0, column=0, sticky="nsew")
    yscroll.grid(row=0, column=1, sticky="ns")
    xscroll.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    from tkinter import Menu, filedialog, messagebox
    menu=Menu(tv,tearoff=False)
    def export():
        filename=filedialog.asksaveasfilename(parent=tv,defaultextension=".csv",filetypes=[("CSV","*.csv")])
        if filename:
            try:export_rows(tv,filename)
            except OSError as exc:messagebox.showerror("Dışa aktarma",str(exc),parent=tv)
    menu.add_command(label="Görünen tabloyu CSV olarak kaydet",command=export)
    tv.bind("<Button-3>",lambda e:menu.tk_popup(e.x_root,e.y_root))
    tv.bind("<Control-s>",lambda e:export())
    return frame, tv


def combo(parent, label, values, width=10, style=None):
    """Etiket + readonly Combobox döndürür."""
    ttk.Label(parent, text=label).pack(side="left")
    cb = ttk.Combobox(parent, values=values, width=width, state="readonly")
    cb.set(values[0])
    cb.pack(side="left", padx=(2, 8))
    return cb


def num(entry):
    v = entry.get().strip().replace(",", ".")
    try:
        return float(v) if v else None
    except ValueError:
        return None


def code_of(label):
    """'Süper Lig (T1)' -> 'T1'; 'Tümü' -> None"""
    if label in ("Tümü", "", None):
        return None
    return label.split("(")[-1].rstrip(")")


class MatchEstimate(ttk.Frame):
    """Show the no-margin 1X2 probabilities for the selected match."""

    def __init__(self, parent):
        super().__init__(parent, style="Panel.TFrame", padding=(12, 8))
        self.match = ttk.Label(self, style="Panel.TLabel")
        self.match.pack(anchor="w")
        self.estimate = ttk.Label(self, style="PanelMuted.TLabel")
        self.estimate.pack(anchor="w", pady=(4, 0))
        self.bands = ttk.Frame(self, style="Panel.TFrame")
        self.probabilities = []
        for col in range(3):
            cell = ttk.Frame(self.bands, style="Panel.TFrame")
            cell.grid(row=0, column=col, sticky="ew", padx=(0, 12))
            self.bands.columnconfigure(col, weight=1, uniform="outcome")
            label = ttk.Label(cell, style="Panel.TLabel")
            label.pack(anchor="w")
            bar = ttk.Progressbar(cell, maximum=100)
            bar.pack(fill="x", pady=(3, 0))
            self.probabilities.append((label, bar))
        self.clear()

    def clear(self):
        self.bands.pack_forget()
        self.match.configure(text="Maç tahmini")
        self.estimate.configure(text="Tablodan bir maç seçin.")

    def show(self, home, away, odds):
        self.match.configure(text=f"{home} – {away}")
        if any(value is None or not isfinite(value) or value <= 1 for value in odds):
            self.bands.pack_forget()
            self.estimate.configure(text="Tahmin için üç MS oranının da mevcut olması gerekir.")
            return
        implied = [1 / value for value in odds]
        total = sum(implied)
        probabilities = [value / total for value in implied]
        outcomes = ("1", "X", "2")
        best = max(probabilities)
        favorites = " / ".join(label for label, value in zip(outcomes, probabilities)
                               if value == best)
        self.estimate.configure(text=f"Marjsız piyasa tahmini · Favori {favorites}")
        self.bands.pack(fill="x", pady=(6, 0))
        for (label, bar), title, probability in zip(
                self.probabilities, ("Ev sahibi", "Beraberlik", "Deplasman"), probabilities):
            label.configure(text=f"{title}  %{probability * 100:.1f}")
            bar.configure(value=probability * 100)
