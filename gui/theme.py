"""Høykontrast fargetemaer (WCAG AA/AAA) for brukervennlig Tkinter-GUI."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    bg_app: str
    bg_panel: str
    bg_input: str
    bg_plot: str
    bg_header: str
    bg_row_alt: str
    bg_selection: str
    fg_primary: str
    fg_secondary: str
    fg_on_accent: str
    border: str
    grid_line: str
    axis_line: str
    accent: str
    accent_hover: str
    rational_color: str
    uncertain_color: str
    irrational_color: str
    filtered_out_color: str
    curve_color: str
    filter_band_fill: str
    filter_line_color: str
    crosshair_color: str
    status_ok: str
    status_warn: str
    status_err: str


LIGHT_THEME = Theme(
    name="light",
    bg_app="#EDF2F7",
    bg_panel="#FFFFFF",
    bg_input="#FFFFFF",
    bg_plot="#FFFFFF",
    bg_header="#0F172A",
    bg_row_alt="#F8FAFC",
    bg_selection="#DBEAFE",
    fg_primary="#0F172A",
    fg_secondary="#334155",
    fg_on_accent="#FFFFFF",
    border="#94A3B8",
    grid_line="#E2E8F0",
    axis_line="#334155",
    accent="#1D4ED8",
    accent_hover="#1E40AF",
    rational_color="#0369A1",
    uncertain_color="#B45309",
    irrational_color="#B91C1C",
    filtered_out_color="#94A3B8",
    curve_color="#475569",
    filter_band_fill="#DBEAFE",
    filter_line_color="#1D4ED8",
    crosshair_color="#0F172A",
    status_ok="#047857",
    status_warn="#B45309",
    status_err="#B91C1C",
)

DARK_THEME = Theme(
    name="dark",
    bg_app="#0B1120",
    bg_panel="#111827",
    bg_input="#1E293B",
    bg_plot="#0F172A",
    bg_header="#020617",
    bg_row_alt="#1E293B",
    bg_selection="#1E3A8A",
    fg_primary="#F8FAFC",
    fg_secondary="#CBD5E1",
    fg_on_accent="#FFFFFF",
    border="#475569",
    grid_line="#1E293B",
    axis_line="#CBD5E1",
    accent="#2563EB",
    accent_hover="#3B82F6",
    rational_color="#38BDF8",
    uncertain_color="#FBBF24",
    irrational_color="#FB7185",
    filtered_out_color="#64748B",
    curve_color="#94A3B8",
    filter_band_fill="#172554",
    filter_line_color="#60A5FA",
    crosshair_color="#F8FAFC",
    status_ok="#34D399",
    status_warn="#FBBF24",
    status_err="#FB7185",
)


def probability_to_color(prob_rational: float, theme: Theme) -> str:
    """Returnerer høykontrast farge basert på P(rasjonalt/repeterende)."""
    if prob_rational >= 0.70:
        return theme.rational_color
    if prob_rational <= 0.30:
        return theme.irrational_color
    return theme.uncertain_color
