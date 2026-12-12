# -*- coding: utf-8 -*-
"""Premium koyu tema — ttk stilleri (clam tabanlı)."""
from tkinter import ttk, font as tkfont

C = {
    "bg":        "#090f1b",   # sayfa arkaplanı (ODDSCOPE lacivert)
    "panel":     "#121e2e",   # kartlar / paneller
    "panel2":    "#1d2c41",   # başlık çubukları, tablo başlıkları
    "border":    "#2b3c52",
    "text":      "#EEF3FA",
    "muted":     "#A3B1C4",
    "accent":    "#2ea043",   # yeşil
    "accent_hi": "#3fb950",
    "blue":      "#58a6ff",
    "blue_sel":  "#235268",
    "red":       "#f85149",
    "yellow":    "#d29922",
    "white":     "#ffffff",
    # ODDSCOPE marka renkleri (logo)
    "cyan":      "#62e7ba",
    "cyan_dim":  "#17a8a8",
    "cyan_dark": "#103b39",
    "navy":      "#111722",
    "sidebar":   "#0e1726",
}

# satır etiketleri (sonuç bazlı renklendirme — koyu tema)
TAG_COLORS = {
    "H": "#0f2f1c",
    "D": "#3a3010",
    "A": "#122a45",
    "pos": "#0f2f1c",
    "neg": "#35121a",
    "W": "#0f2f1c",
    "L": "#35121a",
}

FONT = "Segoe UI"


def apply(root, hide_tabs=True):
    """Tüm uygulamaya premium teması uygula.

    hide_tabs: sekmeler gizlenir (yan menü ile gezinme yapılır).
    """
    style = ttk.Style(root)
    style.theme_use("clam")

    root.configure(bg=C["bg"])
    root.option_add("*Font", (FONT, 9))
    root.option_add("*TCombobox*Listbox.background", C["panel2"])
    root.option_add("*TCombobox*Listbox.foreground", C["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["blue_sel"])
    root.option_add("*TCombobox*Listbox.selectForeground", C["white"])
    root.option_add("*Menu.background", C["panel"])
    root.option_add("*Menu.foreground", C["text"])
    root.option_add("*Menu.activeBackground", C["blue_sel"])

    # --- çerçeveler / etiketler -------------------------------------------
    style.configure(".", background=C["bg"], foreground=C["text"],
                    fieldbackground=C["panel2"], bordercolor=C["border"],
                    lightcolor=C["panel"], darkcolor=C["panel"])
    style.configure("TFrame", background=C["bg"])
    style.configure("Panel.TFrame", background=C["panel"])
    style.configure("Card.TFrame", background=C["panel"], relief="flat")
    style.configure("TLabel", background=C["bg"], foreground=C["text"])
    style.configure("Panel.TLabel", background=C["panel"], foreground=C["text"])
    style.configure("Muted.TLabel", background=C["bg"], foreground=C["muted"])
    style.configure("PanelMuted.TLabel", background=C["panel"],
                    foreground=C["muted"])
    style.configure("Title.TLabel", background=C["bg"], foreground=C["text"],
                    font=(FONT, 15, "bold"))
    style.configure("FeedTitle.TLabel", background=C["panel"], foreground=C["text"],
                    font=(FONT, 21, "bold"))
    style.configure("Subtitle.TLabel", background=C["bg"],
                    foreground=C["muted"], font=(FONT, 10))
    style.configure("Stat.TLabel", background=C["panel"], foreground=C["accent_hi"],
                    font=(FONT, 15, "bold"))
    style.configure("StatBlue.TLabel", background=C["panel"], foreground=C["blue"],
                    font=(FONT, 15, "bold"))
    style.configure("StatMuted.TLabel", background=C["panel"],
                    foreground=C["muted"], font=(FONT, 9))
    style.configure("CardTitle.TLabel", background=C["panel"],
                    foreground=C["muted"], font=(FONT, 9, "bold"))
    style.configure("Warn.TLabel", background=C["bg"], foreground=C["yellow"])

    # --- butonlar ----------------------------------------------------------
    style.configure("TButton", background=C["panel2"], foreground=C["text"],
                    bordercolor=C["border"], focusthickness=1,
                    focuscolor=C["panel2"], padding=(12, 6), relief="flat")
    style.map("TButton",
              background=[("active", C["border"]), ("pressed", C["blue_sel"])],
              foreground=[("disabled", C["muted"])])
    style.configure("Accent.TButton", background=C["accent"],
                    foreground=C["white"], bordercolor=C["accent"],
                    focuscolor=C["accent"], padding=(14, 7), font=(FONT, 9, "bold"))
    style.map("Accent.TButton",
              background=[("active", C["accent_hi"]), ("pressed", C["accent"])])
    style.configure("Blue.TButton", background=C["blue_sel"],
                    foreground=C["white"], bordercolor=C["blue_sel"],
                    focuscolor=C["blue_sel"], padding=(12, 6))
    style.map("Blue.TButton", background=[("active", C["blue"])])
    style.configure("Nav.TButton",background=C["panel"],foreground=C["muted"],padding=(14,8),
                    borderwidth=0,font=(FONT,10,"bold"))
    style.map("Nav.TButton",background=[("active",C["panel2"])],foreground=[("active",C["text"])])
    style.configure("ActiveNav.TButton",background=C["cyan_dark"],foreground=C["cyan"],padding=(14,8),
                    borderwidth=0,font=(FONT,10,"bold"))
    style.map("ActiveNav.TButton",background=[("active",C["cyan_dark"])])
    style.configure("Ghost.TButton", background=C["bg"], foreground=C["muted"],
                    bordercolor=C["border"], focuscolor=C["bg"], padding=(10, 6))
    style.map("Ghost.TButton", background=[("active", C["panel2"])],
              foreground=[("active", C["text"])])

    # --- seçim öğeleri -----------------------------------------------------
    style.configure("TCheckbutton", background=C["bg"], foreground=C["text"],
                    focuscolor=C["bg"], padding=(2, 2))
    style.map("TCheckbutton", background=[("active", C["bg"])],
              foreground=[("active", C["blue"])])
    style.configure("Panel.TCheckbutton", background=C["panel"],
                    foreground=C["text"], focuscolor=C["panel"])
    style.configure("TRadiobutton", background=C["bg"], foreground=C["text"],
                    focuscolor=C["bg"])
    style.configure("Panel.TRadiobutton", background=C["panel"],
                    foreground=C["text"], focuscolor=C["panel"])
    style.configure("TEntry", fieldbackground=C["panel2"], foreground=C["text"],
                    insertcolor=C["text"], bordercolor=C["border"],
                    lightcolor=C["border"], darkcolor=C["border"], padding=4)
    style.map("TEntry", bordercolor=[("focus", C["blue_sel"])],
              lightcolor=[("focus", C["blue_sel"])],
              darkcolor=[("focus", C["blue_sel"])])
    style.configure("TCombobox", fieldbackground=C["panel2"],
                    foreground=C["text"], background=C["panel2"],
                    arrowcolor=C["text"], bordercolor=C["border"], padding=4)
    style.map("TCombobox",
              fieldbackground=[("readonly", C["panel2"])],
              foreground=[("readonly", C["text"])],
              arrowcolor=[("active", C["blue"])],
              bordercolor=[("focus", C["blue_sel"])])
    style.configure("TSpinbox", fieldbackground=C["panel2"], foreground=C["text"],
                    arrowcolor=C["text"], bordercolor=C["border"], padding=4)
    style.map("TSpinbox", fieldbackground=[("readonly", C["panel2"])])

    # --- sekmeler ----------------------------------------------------------
    style.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=(6, 6, 0, 0))
    style.configure("TNotebook.Tab", background=C["panel"], foreground=C["muted"],
                    padding=(14, 8), borderwidth=0, font=(FONT, 9))
    style.map("TNotebook.Tab",
              background=[("selected", C["blue_sel"]), ("active", C["panel2"])],
              foreground=[("selected", C["white"]), ("active", C["text"])])
    if hide_tabs:
        # sekme şeridini tamamen gizle — gezinme yan menüden yapılır
        style.layout("TNotebook", [("TNotebook.client", {"sticky": "nswe"})])

    # --- Labelframe (kart görünümü) ---------------------------------------
    style.configure("TLabelframe", background=C["panel"], bordercolor=C["border"],
                    relief="flat", borderwidth=1)
    style.configure("TLabelframe.Label", background=C["panel"],
                    foreground=C["blue"], font=(FONT, 9, "bold"))

    # --- tablolar ----------------------------------------------------------
    style.configure("Treeview", background=C["panel"], fieldbackground=C["panel"],
                    foreground=C["text"], borderwidth=0, rowheight=max(30, tkfont.nametofont('TkDefaultFont').metrics('linespace') + 12),
                    font=(FONT, 9))
    style.configure("Treeview.Heading", background=C["panel2"],
                    foreground=C["text"], relief="flat", padding=(6, 6),
                    font=(FONT, 9, "bold"))
    style.map("Treeview",
              background=[("selected", C["blue_sel"])],
              foreground=[("selected", C["white"])])
    style.map("Treeview.Heading", background=[("active", C["border"])])

    # --- kaydırma / ilerleme ----------------------------------------------
    style.configure("TScrollbar", background=C["panel2"], troughcolor=C["bg"],
                    bordercolor=C["bg"], arrowcolor=C["text"], relief="flat")
    style.map("TScrollbar", background=[("active", C["border"])])
    style.configure("Horizontal.TProgressbar", troughcolor=C["panel2"],
                    background=C["accent"], bordercolor=C["panel2"],
                    lightcolor=C["accent"], darkcolor=C["accent"])
    style.configure("TSeparator", background=C["border"])
    style.configure("Vertical.TScrollbar", background=C["panel2"],
                    troughcolor=C["bg"], arrowcolor=C["text"])

    # --- yan menü (sidebar) ----------------------------------------------
    style.configure("Sidebar.TFrame", background=C["sidebar"])
    style.configure("Topbar.TFrame", background=C["navy"])
    style.configure("Topbar.TLabel", background=C["navy"], foreground=C["text"])
    style.configure("Brand.TLabel", background=C["navy"], foreground=C["cyan"],
                    font=(FONT, 16, "bold"))
    style.configure("BrandSub.TLabel", background=C["navy"], foreground=C["muted"],
                    font=(FONT, 8))
    style.configure("Chip.TLabel", background=C["panel2"], foreground=C["muted"],
                    font=(FONT, 8), padding=(8, 4))
    style.configure("ChipOn.TLabel", background=C["cyan_dark"],
                    foreground=C["cyan"], font=(FONT, 8, "bold"), padding=(8, 4))
    style.configure("Section.TLabel", background=C["sidebar"],
                    foreground=C["muted"], font=(FONT, 7, "bold"))
    style.configure("Nav.TButton", background=C["sidebar"], foreground=C["muted"],
                    bordercolor=C["sidebar"], focusthickness=1,
                    focuscolor=C["cyan"], padding=(10, 5), relief="flat",
                    font=(FONT, 9), anchor="w")
    style.map("Nav.TButton",
              background=[("active", C["panel2"]), ("pressed", C["cyan_dark"])],
              foreground=[("active", C["text"]), ("pressed", C["cyan"])])
    style.configure("NavActive.TButton", background=C["cyan_dark"],
                    foreground=C["cyan"], bordercolor=C["cyan_dark"],
                    focusthickness=1, focuscolor=C["cyan"],
                    padding=(10, 5), relief="flat", font=(FONT, 9, "bold"),
                    anchor="w")
    style.map("NavActive.TButton",
              background=[("active", C["cyan_dark"]), ("pressed", C["cyan_dark"])],
              foreground=[("active", C["cyan"])])
    style.configure("NavHot.TButton", background=C["cyan"], foreground=C["navy"],
                    bordercolor=C["cyan"], focusthickness=0, focuscolor=C["cyan"],
                    padding=(14, 9), relief="flat", font=(FONT, 9, "bold"),
                    anchor="w")
    style.map("NavHot.TButton",
              background=[("active", C["accent_hi"]), ("pressed", C["cyan"])],
              foreground=[("active", C["navy"])])
    style.configure("SideStat.TLabel", background=C["sidebar"],
                    foreground=C["muted"], font=(FONT, 8))
    # hızlı araç butonları (ü üst şerit, yatay sıra)
    style.configure("Toolbar.TFrame", background=C["bg"])
    style.configure("Quick.TButton", background=C["panel"],
                    foreground=C["text"], bordercolor=C["border"],
                    focusthickness=0, focuscolor=C["panel"],
                    padding=(12, 7), relief="flat", font=(FONT, 9),
                    anchor="center")
    style.map("Quick.TButton",
              background=[("active", C["cyan_dark"]), ("pressed", C["cyan"])],
              foreground=[("active", C["cyan"]), ("pressed", C["navy"])])

    # --- pano kartları ----------------------------------------------------
    style.configure("Kpi.TFrame", background=C["panel"], relief="flat")
    style.configure("KpiTitle.TLabel", background=C["panel"], foreground=C["muted"],
                    font=(FONT, 8, "bold"))
    style.configure("KpiValue.TLabel", background=C["panel"], foreground=C["text"],
                    font=(FONT, 22, "bold"))
    style.configure("KpiDelta.TLabel", background=C["panel"],
                    foreground=C["accent_hi"], font=(FONT, 8))
    style.configure("KpiDeltaNeg.TLabel", background=C["panel"],
                    foreground=C["red"], font=(FONT, 8))
    style.configure("CardHead.TLabel", background=C["panel"],
                    foreground=C["cyan"], font=(FONT, 9, "bold"))
    style.configure("Card.TLabel", background=C["panel"], foreground=C["text"])
    style.configure("CardMuted.TLabel", background=C["panel"], foreground=C["muted"])
    style.configure("Quote.TLabel", background=C["panel"], foreground=C["muted"],
                    font=(FONT, 8, "italic"))
    style.configure("Cyan.TButton", background=C["cyan"], foreground=C["navy"],
                    bordercolor=C["cyan"], focuscolor=C["cyan"],
                    padding=(16, 8), font=(FONT, 9, "bold"))
    style.map("Cyan.TButton",
              background=[("active", "#5ff0f0"), ("pressed", C["cyan_dim"])],
              foreground=[("active", C["navy"])])
    style.configure("Pick.TLabel", background=C["panel2"], foreground=C["cyan"],
                    font=(FONT, 10, "bold"))

    style.configure("Mast.TLabel",background=C["sidebar"],foreground=C["cyan"],font=("Bahnschrift",18,"bold"))
    style.configure("ActiveNav.TButton",background=C["cyan"],foreground=C["navy"],bordercolor=C["cyan"],
                    font=(FONT,10,"bold"),padding=(12,10),anchor="w")
    style.map("ActiveNav.TButton",background=[("active","#defd91")],foreground=[("active",C["navy"])])
    style.configure("Nav.TButton",padding=(12,10),font=(FONT,10))
    style.configure("Title.TLabel",font=(FONT,18,"bold"))
    style.configure("Treeview",rowheight=36,font=(FONT,10))
    style.configure("Treeview.Heading",padding=(3,8),foreground="#c1d2e4")
    style.configure("TNotebook.Tab",padding=(8,7))
    style.configure("Nav.TButton",padding=(11,8))
    style.configure("ActiveNav.TButton",padding=(11,8))
    style.configure("TButton",padding=(8,6))
    style.configure("SideStat.TLabel",font=(FONT,8,"bold"),foreground="#8197b2")
    return style


def tag_tree(tree, colors=None):
    """Treeview'e koyu tema sonuç etiketlerini uygula."""
    colors = colors or TAG_COLORS
    for tag, color in colors.items():
        tree.tag_configure(tag, background=color)
