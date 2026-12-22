"""Startpunkt for Sensor Mønsteranalyse.

Bruk:
    python3 main.py            # Starter Tkinter-grensesnittet
    python3 main.py --demo     # Kjører et eksempel i terminalen og skriver ut (x, y, sannsynlighet)
"""

from __future__ import annotations

import argparse

from analyzer import (
    analyze_sensor_data,
    analyze_sensor_data_detailed,
    filter_by_probability,
    generate_function_data,
)


def run_cli_demo() -> None:
    print("=== Demo: Sensor Mønsteranalyse (CLI) ===\n")
    raw_points, _ = generate_function_data("sqrt(x)", 0, 10, num_points=11)
    tuples = analyze_sensor_data(raw_points, precision=10, mode="round", probability_target="rational")
    detailed = analyze_sensor_data_detailed(raw_points, precision=10, mode="round")

    print("Returnert liste [(x, y, P(rasjonalt))]:")
    for (x, y, p), det in zip(tuples, detailed):
        print(f"  ({x:4.1f}, {y:12.10f}, {p:.4f})  -> {det.pattern_description}")

    filtered = filter_by_probability(tuples, min_probability=0.70, max_probability=1.0)
    print(f"\nFiltrert (P >= 0.70): {len(filtered)} av {len(tuples)} punkter:")
    for item in filtered:
        print(f"  {item}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyser repeterende mønstre i (x, y)-sensordata."
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Kjør en rask terminaldemo i stedet for Tkinter-vinduet.",
    )
    args = parser.parse_args()

    if args.demo:
        run_cli_demo()
    else:
        from gui import launch_gui

        launch_gui()


if __name__ == "__main__":
    main()
