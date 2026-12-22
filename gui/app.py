"""Hovedapplikasjon (Tkinter GUI) for Sensor Mønster- og Sannsynlighetsanalyse."""

from __future__ import annotations

import csv
import tkinter as tk
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional, Tuple

from analyzer.expression import ExpressionError, generate_function_data
from analyzer.pattern_detector import (
    PatternAnalysisResult,
    ProbabilityTarget,
    analyze_sensor_data_detailed,
)
from analyzer.precision import PrecisionMode, to_decimal
from .plots import FunctionPlotCanvas, ProbabilityPlotCanvas
from .theme import DARK_THEME, LIGHT_THEME, Theme

PRESET_FUNCTIONS = [
    ("sqrt(x)  — kvadrattall vs. irrasjonale røtter", "sqrt(x)", "0", "16", "17"),
    ("x / 7  — repeterende desimalmønster (periode 6)", "x / 7", "0", "14", "29"),
    ("1 / (x + 1)  — blanding av endelige og repeterende", "1 / (x + 1)", "0", "15", "16"),
    ("x / 3 + 0.5  — periode 1 (3/6) og endelige tall", "x / 3 + 0.5", "0", "10", "31"),
    ("sin(x)  — hovedsakelig irrasjonale verdier", "sin(x)", "0", "6.2831853", "33"),
    ("pi * x / 4  — irrasjonale multipler av pi", "pi * x / 4", "0", "8", "25"),
]


class ScrollableFrame(ttk.Frame):
    """Vertikalt rullbar container som hindrer overlapp og avkutting på mindre skjermer."""

    def __init__(self, master: tk.Misc, bg: str, width: int = 380) -> None:
        super().__init__(master)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, width=width)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, style="Sidebar.TFrame")

        self._window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)

    def set_bg(self, bg: str) -> None:
        self.canvas.configure(bg=bg)

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._window_id, width=event.width)

    def _on_mousewheel(self, event: tk.Event) -> None:
        if event.num == 4:
            self.canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            self.canvas.yview_scroll(1, "units")
        else:
            delta = -1 if event.delta > 0 else 1
            self.canvas.yview_scroll(delta, "units")

    def _bind_mousewheel(self, _event: tk.Event) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>", self._on_mousewheel)
        self.canvas.bind_all("<Button-5>", self._on_mousewheel)

    def _unbind_mousewheel(self, _event: tk.Event) -> None:
        self.canvas.unbind_all("<MouseWheel>")
        self.canvas.unbind_all("<Button-4>")
        self.canvas.unbind_all("<Button-5>")


class SensorPatternApp(tk.Tk):
    """Brukervennlig og høykontrast GUI for analyse av repeterende mønstre i sensordata."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Sensor Mønsteranalyse — Rasjonale vs. Irrasjonale Tall")
        self.geometry("1320x840")
        self.minsize(1060, 680)

        self.theme: Theme = LIGHT_THEME
        self.style = ttk.Style(self)
        if "clam" in self.style.theme_names():
            self.style.theme_use("clam")

        self.raw_data: List[Tuple[Decimal, Decimal]] = []
        self.results: List[PatternAnalysisResult] = []
        self.passed_mask: List[bool] = []
        self.data_source_label: str = "Funksjon: sqrt(x)"

        self.expr_var = tk.StringVar(value="sqrt(x)")
        self.preset_var = tk.StringVar(value=PRESET_FUNCTIONS[0][0])
        self.x_min_var = tk.StringVar(value="0")
        self.x_max_var = tk.StringVar(value="16")
        self.num_points_var = tk.StringVar(value="17")

        self.precision_var = tk.IntVar(value=10)
        self.mode_var = tk.StringVar(value="round")

        self.filter_enabled_var = tk.BooleanVar(value=True)
        self.target_var = tk.StringVar(value="rational")
        self.min_prob_var = tk.DoubleVar(value=0.50)
        self.max_prob_var = tk.DoubleVar(value=1.00)

        self.status_var = tk.StringVar(value="Klar.")
        self.hover_var = tk.StringVar(
            value="Hold musepekeren over grafene for å inspisere enkeltpunkter."
        )
        self.filter_summary_var = tk.StringVar(value="Ingen data analysert ennå.")
        self.stats_summary_var = tk.StringVar(value="")

        self._table_sort_reverse: dict[str, bool] = {}

        self._build_layout()
        self._apply_theme()
        self._load_sample_text_into_editor()
        self.after(50, self._run_expression_generation)

    def _build_layout(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # 1. Toppbanner
        self.header_frame = tk.Frame(self, height=56, padx=16, pady=10)
        self.header_frame.grid(row=0, column=0, sticky="ew")
        self.header_frame.grid_columnconfigure(0, weight=1)

        title_box = tk.Frame(self.header_frame)
        title_box.grid(row=0, column=0, sticky="w")
        self.title_box = title_box

        self.lbl_app_title = tk.Label(
            title_box,
            text="Sensor Mønsteranalyse",
            font=("TkDefaultFont", 14, "bold"),
        )
        self.lbl_app_title.grid(row=0, column=0, sticky="w")

        self.lbl_app_sub = tk.Label(
            title_box,
            text="Repeterende desimalmønstre, presisjon/trunkering og sannsynlighetsfiltrering",
            font=("TkDefaultFont", 9),
        )
        self.lbl_app_sub.grid(row=1, column=0, sticky="w", pady=(2, 0))

        btn_box = tk.Frame(self.header_frame)
        btn_box.grid(row=0, column=1, sticky="e")
        self.header_btn_box = btn_box

        self.btn_help = ttk.Button(
            btn_box, text="Hjelp / Metode", command=self._show_help_dialog, style="Header.TButton"
        )
        self.btn_help.grid(row=0, column=0, padx=(0, 8))

        self.btn_theme = ttk.Button(
            btn_box, text="Mørk kontrast", command=self._toggle_theme, style="Header.TButton"
        )
        self.btn_theme.grid(row=0, column=1)

        # 2. Hovedområde
        self.paned = ttk.PanedWindow(self, orient="horizontal")
        self.paned.grid(row=1, column=0, sticky="nsew", padx=10, pady=(8, 4))

        self.sidebar_scroll = ScrollableFrame(self.paned, bg=self.theme.bg_app, width=400)
        self.paned.add(self.sidebar_scroll, weight=0)

        self.right_panel = ttk.Frame(self.paned, style="App.TFrame")
        self.paned.add(self.right_panel, weight=1)

        self._build_sidebar(self.sidebar_scroll.inner)
        self._build_right_panel(self.right_panel)

        # 3. Bunnslinje
        self.footer_frame = ttk.Frame(self, style="Footer.TFrame", padding=(14, 6))
        self.footer_frame.grid(row=2, column=0, sticky="ew")
        self.footer_frame.grid_columnconfigure(0, weight=1)

        self.lbl_status = ttk.Label(
            self.footer_frame, textvariable=self.status_var, style="Secondary.TLabel"
        )
        self.lbl_status.grid(row=0, column=0, sticky="w")

    def _build_sidebar(self, parent: ttk.Frame) -> None:
        parent.grid_columnconfigure(0, weight=1)

        # Seksjon 1: Datakilde
        sec_source = ttk.LabelFrame(parent, text=" 1. Datakilde ", padding=(10, 8))
        sec_source.grid(row=0, column=0, sticky="ew", padx=6, pady=(4, 8))
        sec_source.grid_columnconfigure(0, weight=1)

        self.source_tabs = ttk.Notebook(sec_source)
        self.source_tabs.grid(row=0, column=0, sticky="ew")

        tab_func = ttk.Frame(self.source_tabs, padding=(8, 8))
        tab_func.grid_columnconfigure(1, weight=1)
        self.source_tabs.add(tab_func, text="Funksjonsuttrykk")

        ttk.Label(tab_func, text="Forhåndsvalg:").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 3)
        )
        self.cb_preset = ttk.Combobox(
            tab_func,
            textvariable=self.preset_var,
            values=[p[0] for p in PRESET_FUNCTIONS],
            state="readonly",
        )
        self.cb_preset.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.cb_preset.bind("<<ComboboxSelected>>", self._on_preset_selected)

        ttk.Label(tab_func, text="f(x) =").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=4)
        self.ent_expr = ttk.Entry(tab_func, textvariable=self.expr_var)
        self.ent_expr.grid(row=2, column=1, sticky="ew", pady=4)
        self.ent_expr.bind("<Return>", lambda _e: self._run_expression_generation())

        range_row = ttk.Frame(tab_func)
        range_row.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 4))
        for col in (0, 1, 2):
            range_row.grid_columnconfigure(col, weight=1)

        ttk.Label(range_row, text="x min").grid(row=0, column=0, sticky="w")
        ttk.Label(range_row, text="x maks").grid(row=0, column=1, sticky="w", padx=(6, 0))
        ttk.Label(range_row, text="Punkter").grid(row=0, column=2, sticky="w", padx=(6, 0))

        self.ent_xmin = ttk.Entry(range_row, textvariable=self.x_min_var, width=9)
        self.ent_xmin.grid(row=1, column=0, sticky="ew", pady=(2, 0))
        self.ent_xmax = ttk.Entry(range_row, textvariable=self.x_max_var, width=9)
        self.ent_xmax.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(2, 0))
        self.ent_npts = ttk.Entry(range_row, textvariable=self.num_points_var, width=8)
        self.ent_npts.grid(row=1, column=2, sticky="ew", padx=(6, 0), pady=(2, 0))

        self.lbl_expr_hint = ttk.Label(
            tab_func,
            text="Eksempler: sqrt(x), x/7, sin(x), 1/(x+1), pi*x, cos(x)+1/3",
            style="Secondary.TLabel",
            wraplength=330,
        )
        self.lbl_expr_hint.grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 8))

        self.btn_generate = ttk.Button(
            tab_func,
            text="Generer og analyser funksjon",
            style="Accent.TButton",
            command=self._run_expression_generation,
        )
        self.btn_generate.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 0))

        tab_sensor = ttk.Frame(self.source_tabs, padding=(8, 8))
        tab_sensor.grid_columnconfigure(0, weight=1)
        self.source_tabs.add(tab_sensor, text="Sensordata (x, y)")

        ttk.Label(
            tab_sensor,
            text="Skriv inn ett (x, y)-par per linje (komma, semikolon eller mellomrom):",
            wraplength=330,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        txt_frame = ttk.Frame(tab_sensor)
        txt_frame.grid(row=1, column=0, sticky="ew")
        txt_frame.grid_columnconfigure(0, weight=1)

        self.txt_sensor = tk.Text(txt_frame, height=8, width=32, wrap="none", font=("TkFixedFont", 9))
        txt_scroll = ttk.Scrollbar(txt_frame, orient="vertical", command=self.txt_sensor.yview)
        self.txt_sensor.configure(yscrollcommand=txt_scroll.set)
        self.txt_sensor.grid(row=0, column=0, sticky="ew")
        txt_scroll.grid(row=0, column=1, sticky="ns")

        btn_row_s = ttk.Frame(tab_sensor)
        btn_row_s.grid(row=2, column=0, sticky="ew", pady=(8, 6))
        btn_row_s.grid_columnconfigure(0, weight=1)
        btn_row_s.grid_columnconfigure(1, weight=1)

        ttk.Button(btn_row_s, text="Importer CSV...", command=self._import_csv).grid(
            row=0, column=0, sticky="ew", padx=(0, 4)
        )
        ttk.Button(btn_row_s, text="Last eksempeldata", command=self._load_sample_and_analyze).grid(
            row=0, column=1, sticky="ew", padx=(4, 0)
        )

        self.btn_analyze_sensor = ttk.Button(
            tab_sensor,
            text="Analyser sensordata",
            style="Accent.TButton",
            command=self._run_sensor_text_analysis,
        )
        self.btn_analyze_sensor.grid(row=3, column=0, sticky="ew")

        # Seksjon 2: Presisjon og trunkering/avrunding
        sec_prec = ttk.LabelFrame(parent, text=" 2. Presisjon & Trunkering / Avrunding ", padding=(10, 8))
        sec_prec.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 8))
        sec_prec.grid_columnconfigure(0, weight=1)

        prec_top = ttk.Frame(sec_prec)
        prec_top.grid(row=0, column=0, sticky="ew")
        prec_top.grid_columnconfigure(0, weight=1)

        ttk.Label(prec_top, text="Desimalpresisjon før analyse:").grid(row=0, column=0, sticky="w")
        self.lbl_prec_val = ttk.Label(prec_top, text="10 desimaler", style="Bold.TLabel")
        self.lbl_prec_val.grid(row=0, column=1, sticky="e")

        self.scale_prec = ttk.Scale(
            sec_prec,
            from_=2,
            to=20,
            orient="horizontal",
            command=self._on_precision_slider,
        )
        self.scale_prec.set(10)
        self.scale_prec.grid(row=1, column=0, sticky="ew", pady=(6, 8))

        ttk.Label(sec_prec, text="Metode for presisjonsjustering:").grid(
            row=2, column=0, sticky="w", pady=(0, 4)
        )
        ttk.Radiobutton(
            sec_prec,
            text="Avrunding (standard, ROUND_HALF_UP)",
            variable=self.mode_var,
            value="round",
            command=self._reanalyze_current_data,
        ).grid(row=3, column=0, sticky="w", pady=2)
        ttk.Radiobutton(
            sec_prec,
            text="Trunkering (kutter desimaler, ROUND_DOWN)",
            variable=self.mode_var,
            value="truncate",
            command=self._reanalyze_current_data,
        ).grid(row=4, column=0, sticky="w", pady=2)

        # Seksjon 3: Sannsynlighetsfiltrering
        sec_filt = ttk.LabelFrame(parent, text=" 3. Filtrering på sannsynlighet ", padding=(10, 8))
        sec_filt.grid(row=2, column=0, sticky="ew", padx=6, pady=(0, 8))
        sec_filt.grid_columnconfigure(0, weight=1)

        ttk.Checkbutton(
            sec_filt,
            text="Aktiver sannsynlighetsfilter",
            variable=self.filter_enabled_var,
            command=self._apply_filter_and_refresh_views,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        ttk.Label(sec_filt, text="Vis og filtrer basert på:").grid(row=1, column=0, sticky="w")
        ttk.Radiobutton(
            sec_filt,
            text="P(rasjonalt / repeterende mønster)",
            variable=self.target_var,
            value="rational",
            command=self._apply_filter_and_refresh_views,
        ).grid(row=2, column=0, sticky="w", pady=2)
        ttk.Radiobutton(
            sec_filt,
            text="P(irrasjonalt / ikke-repeterende)",
            variable=self.target_var,
            value="irrational",
            command=self._apply_filter_and_refresh_views,
        ).grid(row=3, column=0, sticky="w", pady=(2, 8))

        min_hdr = ttk.Frame(sec_filt)
        min_hdr.grid(row=4, column=0, sticky="ew")
        min_hdr.grid_columnconfigure(0, weight=1)
        ttk.Label(min_hdr, text="Minimum sannsynlighet:").grid(row=0, column=0, sticky="w")
        self.lbl_min_prob = ttk.Label(min_hdr, text="50 %", style="Bold.TLabel")
        self.lbl_min_prob.grid(row=0, column=1, sticky="e")

        self.scale_min_prob = ttk.Scale(
            sec_filt,
            from_=0.0,
            to=1.0,
            orient="horizontal",
            command=self._on_min_prob_slider,
        )
        self.scale_min_prob.set(0.50)
        self.scale_min_prob.grid(row=5, column=0, sticky="ew", pady=(3, 8))

        max_hdr = ttk.Frame(sec_filt)
        max_hdr.grid(row=6, column=0, sticky="ew")
        max_hdr.grid_columnconfigure(0, weight=1)
        ttk.Label(max_hdr, text="Maksimum sannsynlighet:").grid(row=0, column=0, sticky="w")
        self.lbl_max_prob = ttk.Label(max_hdr, text="100 %", style="Bold.TLabel")
        self.lbl_max_prob.grid(row=0, column=1, sticky="e")

        self.scale_max_prob = ttk.Scale(
            sec_filt,
            from_=0.0,
            to=1.0,
            orient="horizontal",
            command=self._on_max_prob_slider,
        )
        self.scale_max_prob.set(1.00)
        self.scale_max_prob.grid(row=7, column=0, sticky="ew", pady=(3, 8))

        self.lbl_filter_summary = ttk.Label(
            sec_filt,
            textvariable=self.filter_summary_var,
            style="Bold.TLabel",
            wraplength=330,
        )
        self.lbl_filter_summary.grid(row=8, column=0, sticky="w", pady=(4, 0))

        # Seksjon 4: Eksport
        sec_exp = ttk.LabelFrame(parent, text=" 4. Eksport av resultater ", padding=(10, 8))
        sec_exp.grid(row=3, column=0, sticky="ew", padx=6, pady=(0, 10))
        sec_exp.grid_columnconfigure(0, weight=1)
        sec_exp.grid_columnconfigure(1, weight=1)

        ttk.Button(sec_exp, text="Eksporter CSV...", command=self._export_csv).grid(
            row=0, column=0, sticky="ew", padx=(0, 4)
        )
        ttk.Button(sec_exp, text="Kopier (x, y, p)", command=self._copy_tuple_list).grid(
            row=0, column=1, sticky="ew", padx=(4, 0)
        )

    def _build_right_panel(self, parent: ttk.Frame) -> None:
        parent.grid_rowconfigure(0, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        self.view_tabs = ttk.Notebook(parent)
        self.view_tabs.grid(row=0, column=0, sticky="nsew")

        # Fane 1: Grafer
        tab_plots = ttk.Frame(self.view_tabs, padding=(10, 8))
        tab_plots.grid_rowconfigure(1, weight=1)
        tab_plots.grid_rowconfigure(2, weight=1)
        tab_plots.grid_columnconfigure(0, weight=1)
        self.view_tabs.add(tab_plots, text="Grafer (Funksjon & Sannsynlighet)")

        self.legend_bar = tk.Frame(tab_plots, padx=10, pady=7, highlightthickness=1)
        self.legend_bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.legend_bar.grid_columnconfigure(4, weight=1)

        self._legend_items: List[Tuple[tk.Canvas, tk.Label, str]] = []
        legend_defs = [
            ("Rasjonalt (≥ 70 %)", "rational"),
            ("Usikker (30–70 %)", "uncertain"),
            ("Irrasjonalt (≤ 30 %)", "irrational"),
            ("Filtrert bort", "filtered"),
        ]
        for col, (text, kind) in enumerate(legend_defs):
            item_frame = tk.Frame(self.legend_bar)
            item_frame.grid(row=0, column=col, sticky="w", padx=(0, 14))
            swatch = tk.Canvas(item_frame, width=14, height=14, highlightthickness=0)
            swatch.grid(row=0, column=0, padx=(0, 5))
            lbl = tk.Label(item_frame, text=text, font=("TkDefaultFont", 9, "bold"))
            lbl.grid(row=0, column=1)
            self._legend_items.append((swatch, lbl, kind))

        self.lbl_stats = tk.Label(
            self.legend_bar,
            textvariable=self.stats_summary_var,
            font=("TkDefaultFont", 9),
            anchor="e",
        )
        self.lbl_stats.grid(row=0, column=4, sticky="e")

        self.func_plot = FunctionPlotCanvas(
            tab_plots, theme=self.theme, on_hover=self._on_plot_hover
        )
        self.func_plot.grid(row=1, column=0, sticky="nsew", pady=(0, 8))

        self.prob_plot = ProbabilityPlotCanvas(
            tab_plots, theme=self.theme, on_hover=self._on_plot_hover
        )
        self.prob_plot.grid(row=2, column=0, sticky="nsew", pady=(0, 8))

        self.hover_bar = tk.Frame(tab_plots, padx=10, pady=6, highlightthickness=1)
        self.hover_bar.grid(row=3, column=0, sticky="ew")
        self.hover_bar.grid_columnconfigure(0, weight=1)

        self.lbl_hover = tk.Label(
            self.hover_bar,
            textvariable=self.hover_var,
            font=("TkFixedFont", 9),
            anchor="w",
            justify="left",
        )
        self.lbl_hover.grid(row=0, column=0, sticky="ew")

        # Fane 2: Datatabell
        tab_table = ttk.Frame(self.view_tabs, padding=(10, 8))
        tab_table.grid_rowconfigure(1, weight=1)
        tab_table.grid_columnconfigure(0, weight=1)
        self.view_tabs.add(tab_table, text="Datatabell (x, y, sannsynlighet)")

        table_hdr = ttk.Frame(tab_table)
        table_hdr.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        table_hdr.grid_columnconfigure(0, weight=1)

        ttk.Label(
            table_hdr,
            text="Klikk på en kolonneoverskrift for å sortere. Rader merket 'Ja' består aktivt filter.",
            style="Secondary.TLabel",
        ).grid(row=0, column=0, sticky="w")

        self.only_filtered_table_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            table_hdr,
            text="Vis kun rader som består filteret",
            variable=self.only_filtered_table_var,
            command=self._refresh_table,
        ).grid(row=0, column=1, sticky="e")

        tree_wrap = ttk.Frame(tab_table)
        tree_wrap.grid(row=1, column=0, sticky="nsew")
        tree_wrap.grid_rowconfigure(0, weight=1)
        tree_wrap.grid_columnconfigure(0, weight=1)

        columns = ("idx", "x", "y_proc", "p_rat", "p_irr", "passed", "pattern")
        self.tree = ttk.Treeview(tree_wrap, columns=columns, show="headings", selectmode="browse")

        headings = {
            "idx": ("#", 46, "center"),
            "x": ("x", 95, "e"),
            "y_proc": ("y (justert presisjon)", 180, "e"),
            "p_rat": ("P(rasjonalt)", 105, "e"),
            "p_irr": ("P(irrasjonalt)", 105, "e"),
            "passed": ("I filter", 72, "center"),
            "pattern": ("Oppdaget desimalmønster", 290, "w"),
        }
        for col_id, (text, width, anchor) in headings.items():
            self.tree.heading(
                col_id,
                text=text,
                command=lambda c=col_id: self._sort_table_by(c),
            )
            self.tree.column(col_id, width=width, minwidth=max(45, width - 25), anchor=anchor)

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

    def _toggle_theme(self) -> None:
        self.theme = DARK_THEME if self.theme.name == "light" else LIGHT_THEME
        self.btn_theme.configure(
            text="Lys kontrast" if self.theme.name == "dark" else "Mørk kontrast"
        )
        self._apply_theme()

    def _apply_theme(self) -> None:
        t = self.theme
        self.configure(bg=t.bg_app)

        self.header_frame.configure(bg=t.bg_header)
        self.title_box.configure(bg=t.bg_header)
        self.header_btn_box.configure(bg=t.bg_header)
        self.lbl_app_title.configure(bg=t.bg_header, fg="#FFFFFF")
        self.lbl_app_sub.configure(bg=t.bg_header, fg="#CBD5E1")

        self.style.configure(".", background=t.bg_panel, foreground=t.fg_primary, font=("TkDefaultFont", 9))
        self.style.configure("App.TFrame", background=t.bg_app)
        self.style.configure("Sidebar.TFrame", background=t.bg_app)
        self.style.configure("Footer.TFrame", background=t.bg_panel)
        self.style.configure("TFrame", background=t.bg_panel)
        self.style.configure("TPanedwindow", background=t.bg_app)
        self.style.configure(
            "TLabelframe",
            background=t.bg_panel,
            bordercolor=t.border,
            relief="solid",
            borderwidth=1,
        )
        self.style.configure(
            "TLabelframe.Label",
            background=t.bg_panel,
            foreground=t.fg_primary,
            font=("TkDefaultFont", 9, "bold"),
        )
        self.style.configure("TLabel", background=t.bg_panel, foreground=t.fg_primary)
        self.style.configure("Secondary.TLabel", background=t.bg_panel, foreground=t.fg_secondary)
        self.style.configure(
            "Bold.TLabel",
            background=t.bg_panel,
            foreground=t.fg_primary,
            font=("TkDefaultFont", 9, "bold"),
        )
        self.style.configure(
            "TEntry",
            fieldbackground=t.bg_input,
            foreground=t.fg_primary,
            bordercolor=t.border,
            insertcolor=t.fg_primary,
            padding=4,
        )
        self.style.configure(
            "TCombobox",
            fieldbackground=t.bg_input,
            background=t.bg_panel,
            foreground=t.fg_primary,
            arrowcolor=t.fg_primary,
            padding=4,
        )
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", t.bg_input)],
            foreground=[("readonly", t.fg_primary)],
        )
        self.style.configure(
            "TButton",
            background=t.bg_row_alt,
            foreground=t.fg_primary,
            bordercolor=t.border,
            padding=(10, 6),
        )
        self.style.map(
            "TButton",
            background=[("active", t.bg_selection)],
            foreground=[("active", t.fg_primary)],
        )
        self.style.configure(
            "Accent.TButton",
            background=t.accent,
            foreground=t.fg_on_accent,
            bordercolor=t.accent,
            font=("TkDefaultFont", 9, "bold"),
            padding=(10, 7),
        )
        self.style.map(
            "Accent.TButton",
            background=[("active", t.accent_hover)],
            foreground=[("active", t.fg_on_accent)],
        )
        self.style.configure(
            "Header.TButton",
            background="#1E293B",
            foreground="#F8FAFC",
            bordercolor="#475569",
            padding=(10, 5),
        )
        self.style.map(
            "Header.TButton",
            background=[("active", "#334155")],
            foreground=[("active", "#FFFFFF")],
        )
        self.style.configure("TRadiobutton", background=t.bg_panel, foreground=t.fg_primary)
        self.style.map("TRadiobutton", background=[("active", t.bg_panel)])
        self.style.configure("TCheckbutton", background=t.bg_panel, foreground=t.fg_primary)
        self.style.map("TCheckbutton", background=[("active", t.bg_panel)])
        self.style.configure("TNotebook", background=t.bg_app, borderwidth=0)
        self.style.configure(
            "TNotebook.Tab",
            background=t.bg_row_alt,
            foreground=t.fg_secondary,
            padding=(12, 6),
            font=("TkDefaultFont", 9, "bold"),
        )
        self.style.map(
            "TNotebook.Tab",
            background=[("selected", t.bg_panel)],
            foreground=[("selected", t.fg_primary)],
        )
        self.style.configure(
            "Treeview",
            background=t.bg_panel,
            fieldbackground=t.bg_panel,
            foreground=t.fg_primary,
            rowheight=26,
            bordercolor=t.border,
        )
        self.style.configure(
            "Treeview.Heading",
            background=t.bg_row_alt,
            foreground=t.fg_primary,
            font=("TkDefaultFont", 9, "bold"),
            padding=(6, 6),
        )
        self.style.map(
            "Treeview",
            background=[("selected", t.bg_selection)],
            foreground=[("selected", t.fg_primary)],
        )

        self.sidebar_scroll.set_bg(t.bg_app)
        self.txt_sensor.configure(
            bg=t.bg_input,
            fg=t.fg_primary,
            insertbackground=t.fg_primary,
            highlightbackground=t.border,
            highlightthickness=1,
            relief="flat",
        )
        self.legend_bar.configure(bg=t.bg_panel, highlightbackground=t.border)
        self.lbl_stats.configure(bg=t.bg_panel, fg=t.fg_secondary)
        self.hover_bar.configure(bg=t.bg_panel, highlightbackground=t.border)
        self.lbl_hover.configure(bg=t.bg_panel, fg=t.fg_primary)

        for swatch, lbl, kind in self._legend_items:
            swatch.master.configure(bg=t.bg_panel)
            swatch.configure(bg=t.bg_panel)
            lbl.configure(bg=t.bg_panel, fg=t.fg_primary)
            swatch.delete("all")
            if kind == "rational":
                swatch.create_oval(2, 2, 12, 12, fill=t.rational_color, outline=t.rational_color)
            elif kind == "uncertain":
                swatch.create_oval(2, 2, 12, 12, fill=t.uncertain_color, outline=t.uncertain_color)
            elif kind == "irrational":
                swatch.create_oval(2, 2, 12, 12, fill=t.irrational_color, outline=t.irrational_color)
            else:
                swatch.create_oval(2, 2, 12, 12, fill=t.bg_panel, outline=t.filtered_out_color, width=2)

        self.tree.tag_configure("even", background=t.bg_panel, foreground=t.fg_primary)
        self.tree.tag_configure("odd", background=t.bg_row_alt, foreground=t.fg_primary)
        self.tree.tag_configure("dim", background=t.bg_panel, foreground=t.fg_secondary)

        self.func_plot.set_theme(t)
        self.prob_plot.set_theme(t)

    def _on_preset_selected(self, _event: tk.Event) -> None:
        selected = self.preset_var.get()
        for label, expr, xmin, xmax, npts in PRESET_FUNCTIONS:
            if label == selected:
                self.expr_var.set(expr)
                self.x_min_var.set(xmin)
                self.x_max_var.set(xmax)
                self.num_points_var.set(npts)
                self._run_expression_generation()
                break

    def _on_precision_slider(self, value: str) -> None:
        val = int(round(float(value)))
        if val != self.precision_var.get():
            self.precision_var.set(val)
            self.lbl_prec_val.configure(text=f"{val} desimaler")
            self._reanalyze_current_data()

    def _on_min_prob_slider(self, value: str) -> None:
        val = round(float(value), 2)
        if val > self.max_prob_var.get():
            val = self.max_prob_var.get()
            self.scale_min_prob.set(val)
        self.min_prob_var.set(val)
        self.lbl_min_prob.configure(text=f"{int(round(val * 100))} %")
        self._apply_filter_and_refresh_views()

    def _on_max_prob_slider(self, value: str) -> None:
        val = round(float(value), 2)
        if val < self.min_prob_var.get():
            val = self.min_prob_var.get()
            self.scale_max_prob.set(val)
        self.max_prob_var.set(val)
        self.lbl_max_prob.configure(text=f"{int(round(val * 100))} %")
        self._apply_filter_and_refresh_views()

    def _run_expression_generation(self) -> None:
        expr = self.expr_var.get().strip()
        try:
            x_min = to_decimal(self.x_min_var.get())
            x_max = to_decimal(self.x_max_var.get())
            n_pts = int(self.num_points_var.get().strip())
            if n_pts > 500:
                raise ValueError("Maks 500 punkter anbefales for god lesbarhet i grafen.")
            data, skipped = generate_function_data(expr, x_min, x_max, n_pts, skip_invalid=True)
        except (ExpressionError, ValueError) as exc:
            messagebox.showerror("Ugyldig funksjon eller intervall", str(exc), parent=self)
            self.status_var.set(f"Feil: {exc}")
            return

        self.raw_data = data
        self.data_source_label = f"Funksjon: f(x) = {expr}"
        self._reanalyze_current_data()
        skip_msg = f" ({skipped} udefinerte punkter hoppet over)" if skipped else ""
        self.status_var.set(f"Genererte {len(data)} punkter for f(x) = {expr}{skip_msg}.")

    def _parse_sensor_text(self, text: str) -> List[Tuple[Decimal, Decimal]]:
        pairs: List[Tuple[Decimal, Decimal]] = []
        for lineno, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if ";" in line:
                parts = [p.strip() for p in line.split(";") if p.strip()]
            elif "," in line:
                parts = [p.strip() for p in line.split(",") if p.strip()]
            else:
                parts = line.split()
            if len(parts) < 2:
                raise ValueError(f"Linje {lineno}: forventet to verdier (x, y), fant '{line}'.")
            try:
                x_val = to_decimal(parts[0])
                y_val = to_decimal(parts[1])
            except ValueError:
                if lineno == 1:
                    continue
                raise ValueError(f"Linje {lineno}: ugyldig tallformat i '{line}'.")
            pairs.append((x_val, y_val))
        if not pairs:
            raise ValueError("Fant ingen gyldige (x, y)-datapunkter.")
        return pairs

    def _run_sensor_text_analysis(self) -> None:
        text = self.txt_sensor.get("1.0", "end")
        try:
            data = self._parse_sensor_text(text)
        except ValueError as exc:
            messagebox.showerror("Ugyldige sensordata", str(exc), parent=self)
            self.status_var.set(f"Feil: {exc}")
            return

        self.raw_data = data
        self.data_source_label = f"Sensordata ({len(data)} målinger)"
        self._reanalyze_current_data()
        self.status_var.set(f"Analyserte {len(data)} sensordata-punkter.")

    def _load_sample_text_into_editor(self) -> None:
        sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_sensor_data.csv"
        if sample_path.exists():
            content = sample_path.read_text(encoding="utf-8")
        else:
            content = (
                "x, y\n"
                "0, 0.5\n"
                "1, 0.333333333333\n"
                "2, 1.414213562373\n"
                "3, 0.142857142857\n"
                "4, 3.141592653590\n"
                "5, 2.25\n"
            )
        self.txt_sensor.delete("1.0", "end")
        self.txt_sensor.insert("1.0", content)

    def _load_sample_and_analyze(self) -> None:
        self._load_sample_text_into_editor()
        self._run_sensor_text_analysis()

    def _import_csv(self) -> None:
        filepath = filedialog.askopenfilename(
            title="Velg CSV-fil med (x, y)-sensordata",
            filetypes=[("CSV / Tekstfiler", "*.csv *.txt"), ("Alle filer", "*.*")],
        )
        if not filepath:
            return
        try:
            content = Path(filepath).read_text(encoding="utf-8")
            self.txt_sensor.delete("1.0", "end")
            self.txt_sensor.insert("1.0", content)
            self._run_sensor_text_analysis()
            self.data_source_label = f"Fil: {Path(filepath).name}"
            self._apply_filter_and_refresh_views()
        except OSError as exc:
            messagebox.showerror("Kunne ikke lese fil", str(exc), parent=self)

    def _reanalyze_current_data(self) -> None:
        if not self.raw_data:
            return
        prec = self.precision_var.get()
        mode: PrecisionMode = "truncate" if self.mode_var.get() == "truncate" else "round"
        self.results = analyze_sensor_data_detailed(self.raw_data, precision=prec, mode=mode)
        self._apply_filter_and_refresh_views()

    def _apply_filter_and_refresh_views(self) -> None:
        if not self.results:
            return

        target: ProbabilityTarget = (
            "irrational" if self.target_var.get() == "irrational" else "rational"
        )
        filter_on = self.filter_enabled_var.get()
        p_min = self.min_prob_var.get()
        p_max = self.max_prob_var.get()

        mask: List[bool] = []
        for r in self.results:
            prob = r.p_rational if target == "rational" else r.p_irrational
            mask.append((p_min <= prob <= p_max) if filter_on else True)
        self.passed_mask = mask

        total = len(self.results)
        kept = sum(1 for m in mask if m)
        pct = (kept / total * 100.0) if total else 0.0
        avg_rat = sum(r.p_rational for r in self.results) / total

        if filter_on:
            lbl_t = "P(rasjonalt)" if target == "rational" else "P(irrasjonalt)"
            self.filter_summary_var.set(
                f"Viser {kept} av {total} punkter ({pct:.1f} %) innenfor {lbl_t} ∈ [{int(p_min*100)} %, {int(p_max*100)} %]"
            )
        else:
            self.filter_summary_var.set(f"Filter av — viser alle {total} punkter.")

        mode_txt = "Avrundet" if self.mode_var.get() == "round" else "Trunkert"
        self.stats_summary_var.set(
            f"{mode_txt} ({self.precision_var.get()} des.)  |  Snitt P(rasj): {avg_rat*100:.1f} %  |  Aktive: {kept}/{total}"
        )

        self.func_plot.update_data(
            self.results,
            self.passed_mask,
            subtitle=f"{self.data_source_label}",
        )
        self.prob_plot.update_data(
            self.results,
            self.passed_mask,
            target=target,
            filter_enabled=filter_on,
            min_prob=p_min,
            max_prob=p_max,
        )
        self._refresh_table()

    def _on_plot_hover(self, idx: Optional[int]) -> None:
        self.func_plot.set_hover_index(idx)
        self.prob_plot.set_hover_index(idx)
        if idx is None or not (0 <= idx < len(self.results)):
            self.hover_var.set(
                "Hold musepekeren over grafene for å inspisere enkeltpunkter."
            )
            return
        r = self.results[idx]
        status = "I filter" if self.passed_mask[idx] else "Filtrert bort"
        self.hover_var.set(
            f"x = {r.x:.6g}  |  y = {r.y_formatted}  |  "
            f"P(rasj) = {r.p_rational*100:.1f}%  |  P(irrasj) = {r.p_irrational*100:.1f}%  |  "
            f"[{status}]  {r.pattern_description}"
        )

    def _refresh_table(self) -> None:
        self.tree.delete(*self.tree.get_children())
        only_filtered = self.only_filtered_table_var.get()
        row_num = 0
        for idx, (r, passed) in enumerate(zip(self.results, self.passed_mask), start=1):
            if only_filtered and not passed:
                continue
            tag = ("even" if row_num % 2 == 0 else "odd") if passed else "dim"
            self.tree.insert(
                "",
                "end",
                values=(
                    idx,
                    f"{r.x:.6g}",
                    r.y_formatted,
                    f"{r.p_rational * 100:.2f} %",
                    f"{r.p_irrational * 100:.2f} %",
                    "Ja" if passed else "Nei",
                    r.pattern_description,
                ),
                tags=(tag,),
            )
            row_num += 1

    def _sort_table_by(self, col_id: str) -> None:
        reverse = self._table_sort_reverse.get(col_id, False)
        self._table_sort_reverse[col_id] = not reverse

        items = [(self.tree.set(k, col_id), k) for k in self.tree.get_children("")]

        def sort_key(pair: Tuple[str, str]):
            val = pair[0].replace("%", "").strip()
            try:
                return (0, float(val))
            except ValueError:
                return (1, val.lower())

        items.sort(key=sort_key, reverse=reverse)
        for index, (_, k) in enumerate(items):
            self.tree.move(k, "", index)

    def _export_csv(self) -> None:
        if not self.results:
            messagebox.showinfo("Ingen data", "Det finnes ingen analyserte data å eksportere.", parent=self)
            return
        filepath = filedialog.asksaveasfilename(
            title="Lagre filtrerte resultater som CSV",
            defaultextension=".csv",
            filetypes=[("CSV-fil", "*.csv")],
            initialfile="analyserte_sensordata.csv",
        )
        if not filepath:
            return
        try:
            with open(filepath, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(
                    ["x", "y_justert", "p_rasjonalt", "p_irrasjonalt", "i_filter", "monster"]
                )
                for r, passed in zip(self.results, self.passed_mask):
                    if passed:
                        writer.writerow(
                            [
                                r.x,
                                r.y_formatted,
                                f"{r.p_rational:.6f}",
                                f"{r.p_irrational:.6f}",
                                "Ja",
                                r.pattern_description,
                            ]
                        )
            self.status_var.set(f"Eksporterte filtrerte data til {filepath}")
        except OSError as exc:
            messagebox.showerror("Eksportfeil", str(exc), parent=self)

    def _copy_tuple_list(self) -> None:
        if not self.results:
            return
        target: ProbabilityTarget = (
            "irrational" if self.target_var.get() == "irrational" else "rational"
        )
        tuples = [
            r.as_tuple(target=target)
            for r, passed in zip(self.results, self.passed_mask)
            if passed
        ]
        formatted = "[\n" + ",\n".join(f"    ({x}, {y}, {p:.6f})" for x, y, p in tuples) + "\n]"
        self.clipboard_clear()
        self.clipboard_append(formatted)
        self.status_var.set(
            f"Kopierte {len(tuples)} (x, y, sannsynlighet)-tupler til utklippstavlen."
        )

    def _show_help_dialog(self) -> None:
        win = tk.Toplevel(self)
        win.title("Hjelp og metodeforklaring")
        win.geometry("620x470")
        win.minsize(500, 380)
        win.configure(bg=self.theme.bg_panel)
        win.transient(self)

        frame = tk.Frame(win, bg=self.theme.bg_panel, padx=18, pady=16)
        frame.pack(fill="both", expand=True)

        help_text = (
            "SLIK FUNGERER ANALYSEN\n"
            "• Rasjonale tall har enten endelig desimalutvikling (f.eks. 0.250000...) eller\n"
            "  en periodisk repeterende siffersekvens (f.eks. 1/3 = 0.3333..., 1/7 = 0.142857142857...).\n"
            "• Irrasjonale tall (f.eks. π, √2, sin(1)) har uendelig, ikke-repeterende desimalutvikling.\n"
            "  (Merk: Matematisk er både rasjonale og irrasjonale tall delmengder av de reelle tallene.)\n\n"
            "PRESISJON, TRUNKERING OG AVRUNDING\n"
            "• Før mønstersøket kjøres, justeres hver y-verdi til valgt antall desimaler.\n"
            "• Ved Avrunding (ROUND_HALF_UP) tar algoritmen også hensyn til at siste siffer\n"
            "  kan være rundet opp (f.eks. gjenkjennes 0.66666667 som repeterende '6').\n"
            "• Ved lav presisjon øker usikkerheten naturlig (sannsynligheten trekkes mot midten).\n"
            "  Prøv å dra presisjonsbryteren for å se hvordan 1/7 og √2 skiller lag!\n\n"
            "STØTTEDE FUNKSJONER I UTTRYKKSFELTET\n"
            "• Operatorer: +, -, *, /, //, %, ** (eller ^)\n"
            "• Funksjoner: sin, cos, tan, asin, acos, atan, sqrt, exp, ln, log, log10, abs, floor, ceil\n"
            "• Konstanter: pi, e, tau, phi\n"
        )

        txt = tk.Text(
            frame,
            wrap="word",
            bg=self.theme.bg_panel,
            fg=self.theme.fg_primary,
            font=("TkDefaultFont", 10),
            relief="flat",
            highlightthickness=0,
        )
        txt.insert("1.0", help_text)
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True)

        ttk.Button(frame, text="Lukk", style="Accent.TButton", command=win.destroy).pack(
            anchor="e", pady=(10, 0)
        )


def launch_gui() -> None:
    app = SensorPatternApp()
    app.mainloop()
