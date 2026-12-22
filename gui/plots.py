"""Egendefinerte Tkinter Canvas-grafer uten tekstoverlapp og med høy kontrast."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import font as tkfont
from typing import Callable, List, Optional, Sequence, Tuple

from analyzer.pattern_detector import PatternAnalysisResult, ProbabilityTarget
from .theme import Theme, probability_to_color


def compute_nice_ticks(v_min: float, v_max: float, max_ticks: int) -> List[float]:
    """Beregner pene, jevnt fordelte akseverdier uten overlapping."""
    if max_ticks < 2:
        max_ticks = 2
    if math.isnan(v_min) or math.isnan(v_max):
        return [0.0, 1.0]
    if abs(v_max - v_min) < 1e-12:
        delta = 1.0 if abs(v_min) < 1e-12 else abs(v_min) * 0.2
        v_min -= delta
        v_max += delta

    span = v_max - v_min
    raw_step = span / max(1, max_ticks - 1)
    exponent = math.floor(math.log10(raw_step))
    fraction = raw_step / (10 ** exponent)

    if fraction <= 1.0:
        nice_frac = 1.0
    elif fraction <= 2.0:
        nice_frac = 2.0
    elif fraction <= 2.5:
        nice_frac = 2.5
    elif fraction <= 5.0:
        nice_frac = 5.0
    else:
        nice_frac = 10.0

    step = nice_frac * (10 ** exponent)
    start = math.ceil((v_min - 1e-12) / step) * step
    ticks: List[float] = []
    val = start
    guard = 0
    while val <= v_max + step * 1e-6 and guard < 100:
        if abs(val) < step * 1e-9:
            val = 0.0
        ticks.append(val)
        val += step
        guard += 1
    return ticks if len(ticks) >= 2 else [v_min, v_max]


def format_tick_label(val: float, is_percent: bool = False) -> str:
    """Formaterer akseverdier kompakt slik at de aldri tar unødig plass."""
    if is_percent:
        return f"{int(round(val * 100))} %"
    if abs(val) < 1e-12:
        return "0"
    if abs(val) >= 10000 or abs(val) < 0.001:
        return f"{val:.2e}"
    return f"{val:.4g}"


class BasePlotCanvas(tk.Canvas):
    """Baseklasse for responsive, overlappsfrie Tkinter-grafer."""

    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        on_hover: Optional[Callable[[Optional[int]], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(
            master,
            bg=theme.bg_plot,
            highlightthickness=1,
            highlightbackground=theme.border,
            **kwargs,
        )
        self.theme = theme
        self.on_hover = on_hover
        self._results: List[PatternAnalysisResult] = []
        self._passed_mask: List[bool] = []
        self._hover_idx: Optional[int] = None
        self._point_coords: List[Tuple[float, float]] = []
        self._plot_box: Tuple[float, float, float, float] = (75, 34, 400, 220)

        self.font_title = tkfont.Font(family="TkDefaultFont", size=10, weight="bold")
        self.font_tick = tkfont.Font(family="TkDefaultFont", size=9)
        self.font_axis = tkfont.Font(family="TkDefaultFont", size=9, weight="bold")

        self.bind("<Configure>", self._on_resize)
        self.bind("<Motion>", self._on_mouse_move)
        self.bind("<Leave>", self._on_mouse_leave)

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.configure(bg=theme.bg_plot, highlightbackground=theme.border)
        self.redraw()

    def set_hover_index(self, idx: Optional[int]) -> None:
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.redraw()

    def _on_resize(self, _event: tk.Event) -> None:
        self.redraw()

    def _on_mouse_move(self, event: tk.Event) -> None:
        if not self._point_coords:
            return
        x0, y0, x1, y1 = self._plot_box
        if not (x0 - 12 <= event.x <= x1 + 12 and y0 - 12 <= event.y <= y1 + 12):
            if self._hover_idx is not None and self.on_hover:
                self.on_hover(None)
            return

        best_idx: Optional[int] = None
        best_dist = float("inf")
        for idx, (px, py) in enumerate(self._point_coords):
            dx = abs(event.x - px)
            dy = abs(event.y - py) * 0.35
            dist = math.hypot(dx, dy)
            if dist < best_dist:
                best_dist = dist
                best_idx = idx

        if best_dist <= 42 and best_idx is not None:
            if self.on_hover:
                self.on_hover(best_idx)
        elif self._hover_idx is not None and self.on_hover:
            self.on_hover(None)

    def _on_mouse_leave(self, _event: tk.Event) -> None:
        if self._hover_idx is not None and self.on_hover:
            self.on_hover(None)

    def _draw_empty_state(self, message: str) -> None:
        w = max(self.winfo_width(), 200)
        h = max(self.winfo_height(), 120)
        self.create_text(
            w / 2,
            h / 2,
            text=message,
            fill=self.theme.fg_secondary,
            font=self.font_title,
            justify="center",
        )

    def _draw_axes_and_grid(
        self,
        title: str,
        y_unit_label: str,
        x_label: str,
        x_min: float,
        x_max: float,
        y_min: float,
        y_max: float,
        y_is_percent: bool = False,
        fixed_y_ticks: Optional[Sequence[float]] = None,
    ) -> Tuple[float, float, float, float]:
        w = max(self.winfo_width(), 280)
        h = max(self.winfo_height(), 160)

        top_margin = 36
        bottom_margin = 46
        right_margin = 24

        avail_h = max(60, h - top_margin - bottom_margin)
        max_y_ticks = max(2, min(7, avail_h // 34))
        y_ticks = (
            list(fixed_y_ticks)
            if fixed_y_ticks is not None
            else compute_nice_ticks(y_min, y_max, max_y_ticks)
        )
        y_labels = [format_tick_label(v, is_percent=y_is_percent) for v in y_ticks]
        max_y_w = max((self.font_tick.measure(lbl) for lbl in y_labels), default=36)
        left_margin = max(72, max_y_w + 22)

        x0, y0 = float(left_margin), float(top_margin)
        x1, y1 = float(w - right_margin), float(h - bottom_margin)
        if x1 <= x0 + 40:
            x1 = x0 + 40
        if y1 <= y0 + 40:
            y1 = y0 + 40
        self._plot_box = (x0, y0, x1, y1)

        # Y-enhet til venstre og tittel til høyre — med avkorting dersom vinduet er svært smalt
        y_unit_w = self.font_axis.measure(y_unit_label)
        avail_title_w = max(80, int((x1 - x0) - y_unit_w - 16))
        shown_title = title
        while len(shown_title) > 12 and self.font_title.measure(shown_title) > avail_title_w:
            shown_title = shown_title[:-4] + "..."

        self.create_text(
            x0,
            15,
            text=y_unit_label,
            anchor="w",
            fill=self.theme.fg_secondary,
            font=self.font_axis,
        )
        self.create_text(
            x1,
            15,
            text=shown_title,
            anchor="e",
            fill=self.theme.fg_primary,
            font=self.font_title,
        )

        # Y-rutenett og etiketter med anti-overlapp-sjekk
        last_y_px: Optional[float] = None
        for val, lbl in zip(y_ticks, y_labels):
            if val < y_min - 1e-9 or val > y_max + 1e-9:
                continue
            py = y1 - ((val - y_min) / (y_max - y_min)) * (y1 - y0)
            self.create_line(x0, py, x1, py, fill=self.theme.grid_line, width=1)
            if last_y_px is None or abs(py - last_y_px) >= 18:
                self.create_line(x0 - 5, py, x0, py, fill=self.theme.axis_line, width=1)
                self.create_text(
                    x0 - 9,
                    py,
                    text=lbl,
                    anchor="e",
                    fill=self.theme.fg_primary,
                    font=self.font_tick,
                )
                last_y_px = py

        # X-rutenett og etiketter med breddemåling (garantert null overlapp)
        avail_w = max(80, int(x1 - x0))
        sample_w = max(
            self.font_tick.measure(format_tick_label(x_min)),
            self.font_tick.measure(format_tick_label(x_max)),
            42,
        )
        max_x_ticks = max(2, min(10, avail_w // (sample_w + 26)))
        x_ticks = compute_nice_ticks(x_min, x_max, max_x_ticks)

        last_x_right = -1e9
        for val in x_ticks:
            if val < x_min - 1e-9 or val > x_max + 1e-9:
                continue
            px = x0 + ((val - x_min) / (x_max - x_min)) * (x1 - x0)
            self.create_line(px, y0, px, y1, fill=self.theme.grid_line, width=1)
            lbl = format_tick_label(val)
            lbl_w = self.font_tick.measure(lbl)
            left_edge = px - lbl_w / 2.0
            if (
                left_edge >= last_x_right + 10
                and px - lbl_w / 2.0 >= x0 - 10
                and px + lbl_w / 2.0 <= w - 4
            ):
                self.create_line(px, y1, px, y1 + 5, fill=self.theme.axis_line, width=1)
                self.create_text(
                    px,
                    y1 + 10,
                    text=lbl,
                    anchor="n",
                    fill=self.theme.fg_primary,
                    font=self.font_tick,
                )
                last_x_right = px + lbl_w / 2.0

        self.create_rectangle(x0, y0, x1, y1, outline=self.theme.axis_line, width=1)

        self.create_text(
            (x0 + x1) / 2.0,
            h - 11,
            text=x_label,
            anchor="center",
            fill=self.theme.fg_secondary,
            font=self.font_axis,
        )

        return (x0, y0, x1, y1)

    def redraw(self) -> None:
        raise NotImplementedError


class FunctionPlotCanvas(BasePlotCanvas):
    """Plotter (x, y)-funksjon/sensordata fargekodet etter sannsynlighet."""

    def __init__(self, master: tk.Misc, theme: Theme, **kwargs) -> None:
        super().__init__(master, theme, **kwargs)
        self._subtitle = "Funksjonsplot: y(x)"

    def update_data(
        self,
        results: Sequence[PatternAnalysisResult],
        passed_mask: Sequence[bool],
        subtitle: str = "Funksjonsplot: y(x)",
    ) -> None:
        self._results = list(results)
        self._passed_mask = list(passed_mask)
        self._subtitle = subtitle
        self._hover_idx = None
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        self._point_coords = []
        if not self._results:
            self._draw_empty_state("Ingen data å vise. Generer en funksjon eller last inn sensordata.")
            return

        xs = [r.x for r in self._results]
        ys = [float(r.y_processed) for r in self._results]

        x_min, x_max = min(xs), max(xs)
        y_min, y_max = min(ys), max(ys)

        if abs(x_max - x_min) < 1e-12:
            x_min -= 1.0
            x_max += 1.0
        else:
            x_pad = (x_max - x_min) * 0.04
            x_min -= x_pad
            x_max += x_pad

        if abs(y_max - y_min) < 1e-12:
            delta = 1.0 if abs(y_min) < 1e-12 else abs(y_min) * 0.2
            y_min -= delta
            y_max += delta
        else:
            y_pad = (y_max - y_min) * 0.12
            y_min -= y_pad
            y_max += y_pad

        x0, y0, x1, y1 = self._draw_axes_and_grid(
            title=self._subtitle,
            y_unit_label="y-verdi",
            x_label="x (sensorposisjon / variabel)",
            x_min=x_min,
            x_max=x_max,
            y_min=y_min,
            y_max=y_max,
            y_is_percent=False,
        )

        if y_min < 0.0 < y_max:
            zero_y = y1 - ((0.0 - y_min) / (y_max - y_min)) * (y1 - y0)
            self.create_line(x0, zero_y, x1, zero_y, fill=self.theme.border, dash=(4, 4), width=1)

        coords: List[Tuple[float, float]] = []
        for r in self._results:
            px = x0 + ((r.x - x_min) / (x_max - x_min)) * (x1 - x0)
            py = y1 - ((float(r.y_processed) - y_min) / (y_max - y_min)) * (y1 - y0)
            coords.append((px, py))
        self._point_coords = coords

        order = sorted(range(len(self._results)), key=lambda i: self._results[i].x)
        if len(order) >= 2:
            flat_pts: List[float] = []
            for idx in order:
                flat_pts.extend(coords[idx])
            self.create_line(*flat_pts, fill=self.theme.curve_color, width=2, smooth=False)

        for idx, r in enumerate(self._results):
            if self._passed_mask[idx]:
                continue
            px, py = coords[idx]
            rad = 4
            self.create_oval(
                px - rad,
                py - rad,
                px + rad,
                py + rad,
                fill=self.theme.bg_plot,
                outline=self.theme.filtered_out_color,
                width=1.5,
            )

        for idx, r in enumerate(self._results):
            if not self._passed_mask[idx]:
                continue
            px, py = coords[idx]
            col = probability_to_color(r.p_rational, self.theme)
            rad = 5
            self.create_oval(
                px - rad,
                py - rad,
                px + rad,
                py + rad,
                fill=col,
                outline=self.theme.bg_plot,
                width=1.5,
            )

        if self._hover_idx is not None and 0 <= self._hover_idx < len(coords):
            hx, hy = coords[self._hover_idx]
            self.create_line(hx, y0, hx, y1, fill=self.theme.crosshair_color, dash=(3, 3), width=1)
            self.create_oval(
                hx - 8,
                hy - 8,
                hx + 8,
                hy + 8,
                outline=self.theme.crosshair_color,
                width=2,
            )


class ProbabilityPlotCanvas(BasePlotCanvas):
    """Plotter sannsynlighet P(rasjonalt) eller P(irrasjonalt) langs x med filterbånd."""

    def __init__(self, master: tk.Misc, theme: Theme, **kwargs) -> None:
        super().__init__(master, theme, **kwargs)
        self._target: ProbabilityTarget = "rational"
        self._filter_enabled = False
        self._min_prob = 0.5
        self._max_prob = 1.0

    def update_data(
        self,
        results: Sequence[PatternAnalysisResult],
        passed_mask: Sequence[bool],
        target: ProbabilityTarget = "rational",
        filter_enabled: bool = False,
        min_prob: float = 0.5,
        max_prob: float = 1.0,
    ) -> None:
        self._results = list(results)
        self._passed_mask = list(passed_mask)
        self._target = target
        self._filter_enabled = filter_enabled
        self._min_prob = min_prob
        self._max_prob = max_prob
        self._hover_idx = None
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        self._point_coords = []
        if not self._results:
            self._draw_empty_state("Sannsynlighetsgraf vises her når data er analysert.")
            return

        xs = [r.x for r in self._results]
        x_min, x_max = min(xs), max(xs)
        if abs(x_max - x_min) < 1e-12:
            x_min -= 1.0
            x_max += 1.0
        else:
            x_pad = (x_max - x_min) * 0.04
            x_min -= x_pad
            x_max += x_pad

        title = (
            "Sannsynlighet for rasjonalt / repeterende mønster"
            if self._target == "rational"
            else "Sannsynlighet for irrasjonalt (ikke-repeterende) tall"
        )
        y_unit = "P(rasjonalt)" if self._target == "rational" else "P(irrasjonalt)"

        x0, y0, x1, y1 = self._draw_axes_and_grid(
            title=title,
            y_unit_label=y_unit,
            x_label="x (sensorposisjon / variabel)",
            x_min=x_min,
            x_max=x_max,
            y_min=0.0,
            y_max=1.0,
            y_is_percent=True,
            fixed_y_ticks=[0.0, 0.25, 0.50, 0.75, 1.0],
        )

        if self._filter_enabled:
            py_top = y1 - self._max_prob * (y1 - y0)
            py_bot = y1 - self._min_prob * (y1 - y0)
            self.create_rectangle(
                x0 + 1,
                py_top,
                x1 - 1,
                py_bot,
                fill=self.theme.filter_band_fill,
                outline="",
            )
            for val in (0.25, 0.50, 0.75):
                py = y1 - val * (y1 - y0)
                self.create_line(x0, py, x1, py, fill=self.theme.grid_line, width=1)
            self.create_line(
                x0, py_top, x1, py_top, fill=self.theme.filter_line_color, dash=(5, 3), width=1.5
            )
            self.create_line(
                x0, py_bot, x1, py_bot, fill=self.theme.filter_line_color, dash=(5, 3), width=1.5
            )

        coords: List[Tuple[float, float]] = []
        for idx, r in enumerate(self._results):
            prob = r.p_rational if self._target == "rational" else r.p_irrational
            px = x0 + ((r.x - x_min) / (x_max - x_min)) * (x1 - x0)
            py = y1 - prob * (y1 - y0)
            coords.append((px, py))

            passed = self._passed_mask[idx]
            col = probability_to_color(r.p_rational, self.theme) if passed else self.theme.filtered_out_color

            self.create_line(
                px,
                y1,
                px,
                py,
                fill=col,
                width=2 if passed else 1,
                dash=() if passed else (2, 3),
            )
            rad = 5 if passed else 4
            self.create_oval(
                px - rad,
                py - rad,
                px + rad,
                py + rad,
                fill=col if passed else self.theme.bg_plot,
                outline=self.theme.bg_plot if passed else self.theme.filtered_out_color,
                width=1.5,
            )

        self._point_coords = coords

        if self._hover_idx is not None and 0 <= self._hover_idx < len(coords):
            hx, hy = coords[self._hover_idx]
            self.create_line(hx, y0, hx, y1, fill=self.theme.crosshair_color, dash=(3, 3), width=1)
            self.create_oval(
                hx - 8,
                hy - 8,
                hx + 8,
                hy + 8,
                outline=self.theme.crosshair_color,
                width=2,
            )
