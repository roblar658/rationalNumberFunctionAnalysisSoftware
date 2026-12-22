# Sensor Mønsteranalyse (Python 3 + Tkinter)

Et komplett Python 3-prosjekt uten eksterne avhengigheter (kun standardbiblioteket) for å analysere `(x, y)`-sensordata og genererte funksjonsverdier ved å se etter **repeterende desimalmønstre**.

## Bilder

<img width="956" height="540" alt="image" src="https://github.com/user-attachments/assets/862872a1-b504-4416-a719-35b6221482de" />
<img width="959" height="539" alt="image" src="https://github.com/user-attachments/assets/e5f44f85-ef65-440f-9dbe-e3845792e152" />
<img width="959" height="537" alt="image" src="https://github.com/user-attachments/assets/feeb90c4-eee6-48b7-9b6c-f5e975827fe3" />
<img width="959" height="545" alt="image" src="https://github.com/user-attachments/assets/93dddcb1-c6db-49b3-8060-d85d7bb75eaa" />

## Funksjoner

- **Mønsteranalyse og sannsynlighet**: Tar inn `(x, y)`-data og returnerer en liste med `(x, y, sannsynlighet)` basert på avsluttende nuller og periodiske repeterende siffersekvenser (inkludert støtte for avrundet siste siffer, f.eks. `2/3 ≈ 0.66666667`).
- **Presisjonskontroll før analyse**: Velg antall desimaler (`2–20`) samt modus (**Avrunding** `ROUND_HALF_UP` eller **Trunkering** `ROUND_DOWN`).
- **Funksjonsgenerator**: Skriv inn matematiske uttrykk som `sqrt(x)`, `x / 7`, `1 / (x + 1)`, `sin(x)`, `pi * x / 4`, som evalueres med høy `Decimal`-presisjon før trunkering/avrunding.
- **Sannsynlighetsfiltrering**: Filtrer punkter interaktivt basert på sannsynlighetsintervall `[min, maks]` for både rasjonalt (repeterende/endelig) og irrasjonalt (ikke-repeterende).
- **Brukervennlig Tkinter-GUI**:
  - Høykontrast **Lys** og **Mørk** modus (WCAG AA/AAA).
  - Rullbart kontrollpanel og egne grafer med dynamisk aksetekst som unngår overlapp.
  - Synkronisert funksjonsgraf og sannsynlighetsgraf med hover-inspektør i egen bunnlinje.
  - Sorterbar datatabell, CSV-import/eksport og kopiering av `(x, y, sannsynlighet)`-listen.

## Kjøring

Krav: Python 3.9+ med `tkinter` (inkludert i standard Python på Windows og macOS; på Debian/Ubuntu ved behov: `sudo apt install python3-tk`).

```bash
# Start det grafiske brukergrensesnittet
python3 main.py

# Kjør en rask terminaldemo
python3 main.py --demo

# Kjør enhetstestene
python3 -m unittest discover -s tests -v
```

## Bruk som Python-modul

```python
from analyzer import analyze_sensor_data, filter_by_probability, generate_function_data

# 1. Generer data fra funksjonsuttrykk
data, _ = generate_function_data("sqrt(x)", x_start=0, x_end=9, num_points=10)

# 2. Kjør presisjonsjustering (avrunding/trunkering) og mønsteranalyse
resultater = analyze_sensor_data(
    data,
    precision=10,
    mode="round",                   # eller "truncate"
    probability_target="rational",  # eller "irrational"
)
# Returnerer liste av (x, y, sannsynlighet)

# 3. Filtrer på sannsynlighet
filtrert = filter_by_probability(resultater, min_probability=0.70, max_probability=1.0)
print(filtrert)
```

## Prosjektstruktur

```text
sensor_pattern_analyzer/
├── main.py                     # Startpunkt (GUI og --demo)
├── README.md                   # Dokumentasjon
├── analyzer/
│   ├── __init__.py
│   ├── precision.py            # Decimal-konvertering, avrunding og trunkering
│   ├── expression.py           # Sikker AST-uttrykksevaluator med høy presisjon
│   └── pattern_detector.py     # Repeterende mønstre, sannsynlighet og filtrering
├── gui/
│   ├── __init__.py
│   ├── theme.py                # Høykontrast lys/mørk fargepalett
│   ├── plots.py                # Overlappsfrie Tkinter Canvas-grafer
│   └── app.py                  # Hovedvindu, kontroller, tabell og eksport
├── data/
│   └── sample_sensor_data.csv  # Eksempeldata
└── tests/
    └── test_analyzer.py        # Enhetstester
```
