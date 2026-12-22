"""Gjenkjenning av repeterende desimalmønstre og sannsynlighetsestimering.

Estimerer sannsynligheten for at et tall (etter trunkering eller avrunding til
en gitt desimalpresisjon) representerer et rasjonalt tall (endelig eller
periodisk repeterende desimalutvikling) kontra et irrasjonalt tall
(ikke-repeterende desimalutvikling).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, List, Literal, Sequence, Tuple, Union

from .precision import (
    NumberLike,
    PrecisionMode,
    adjust_precision,
    format_fixed_decimal,
    to_decimal,
)

ProbabilityTarget = Literal["rational", "irrational"]


@dataclass(frozen=True)
class PatternAnalysisResult:
    """Detaljert resultat for ett sensordatapunkt (x, y)."""

    x: float
    y_raw: float
    y_processed: Decimal
    y_formatted: str
    p_rational: float
    p_irrational: float
    detected_prefix: str
    detected_cycle: str
    period: int
    repetitions: float
    evidence_score: float
    pattern_description: str

    def as_tuple(self, target: ProbabilityTarget = "rational") -> Tuple[float, float, float]:
        """Returnerer (x, y, sannsynlighet) på standardformatet."""
        prob = self.p_rational if target == "rational" else self.p_irrational
        return (self.x, float(self.y_processed), prob)


def _sigmoid(z: float) -> float:
    if z >= 35:
        return 1.0
    if z <= -35:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def _matches_repeating_tail(
    int_part: str,
    prefix: str,
    cycle: str,
    target_abs: Decimal,
    decimals: int,
    mode: PrecisionMode,
) -> bool:
    """Verifiserer om (prefix, cycle) gjengir target_abs eksakt etter avrunding/trunkering."""
    if not cycle:
        return False

    needed = decimals - len(prefix) + 4
    repeats = (needed // len(cycle)) + 2
    extended_frac = prefix + (cycle * repeats)
    candidate_str = f"{int_part}.{extended_frac[: decimals + 4]}"
    candidate_dec = adjust_precision(Decimal(candidate_str), decimals=decimals, mode=mode)
    return candidate_dec == target_abs


def detect_repeating_pattern(
    value: Decimal,
    decimals: int,
    mode: PrecisionMode = "round",
) -> Tuple[str, str, float, float]:
    """Finner beste repeterende mønster i desimaldelen til `value`.

    Returns:
        Tuple av (prefix, cycle, repetitions, evidence_score):
        - prefix: Ikke-repeterende prefiks før syklusen starter.
        - cycle: Det repeterende siffermønsteret (f.eks. '3', '142857', '0').
        - repetitions: Antall ganger syklusen gjentas i desimalstrengen.
        - evidence_score: Informasjonsbasert evidensscore (> 0 støtter rasjonalt mønster).
    """
    if decimals == 0:
        return ("", "0", 1.0, 0.8)

    abs_val = abs(value)
    fixed = format_fixed_decimal(abs_val, decimals)
    if "." in fixed:
        int_part, frac_part = fixed.split(".", 1)
    else:
        int_part, frac_part = fixed, ""

    L = len(frac_part)
    if L == 0:
        return ("", "0", 1.0, 0.8)

    # 1. Sjekk endelig desimaltall (avsluttende nuller = repeterende '0')
    stripped = frac_part.rstrip("0")
    trailing_zeros = L - len(stripped)

    best_prefix = ""
    best_cycle = ""
    best_reps = 0.0
    best_evidence = 0.0

    if trailing_zeros >= 1:
        s = len(stripped)
        if s == 0:
            ev_zero = float(L) - math.log10(2.0)
        else:
            ev_zero = float(trailing_zeros) - math.log10(s + 2.0)
        if ev_zero > best_evidence:
            best_evidence = ev_zero
            best_prefix = stripped
            best_cycle = "0"
            best_reps = float(trailing_zeros)

    # 2. Søk etter ikke-null repeterende sykluser (prefix + cycle + cycle + ...)
    # For avrundingsmodus sjekkes også frac_part[:-1] slik at f.eks. 0.66666667
    # eller 0.1428571429 gjenkjennes eksakt via avrundingsverifikasjon.
    search_bases = [frac_part]
    if mode == "round" and L >= 3:
        search_bases.append(frac_part[:-1])

    max_period = max(1, (2 * L) // 3)
    verified_candidates = set()

    for base in search_bases:
        b_len = len(base)
        for s in range(0, b_len - 1):
            remaining = b_len - s
            if remaining < 2:
                continue
            prefix = base[:s]
            upper_p = min(max_period, remaining - 1)
            for p in range(1, upper_p + 1):
                cycle = base[s : s + p]
                if set(cycle) == {"0"}:
                    continue
                if p > 1 and (cycle + cycle).find(cycle, 1) < p:
                    continue

                tail = base[s:]
                expected_tail = (cycle * ((len(tail) // p) + 2))[: len(tail)]
                if tail != expected_tail:
                    continue

                key = (prefix, cycle)
                if key in verified_candidates:
                    continue
                verified_candidates.add(key)

                if not _matches_repeating_tail(
                    int_part=int_part,
                    prefix=prefix,
                    cycle=cycle,
                    target_abs=abs_val,
                    decimals=decimals,
                    mode=mode,
                ):
                    continue

                tail_len = L - s
                matched_digits = tail_len - p
                if matched_digits <= 0:
                    continue

                reps = tail_len / float(p)
                if p >= 2 and reps < 1.5:
                    continue
                if p >= 4 and matched_digits < 3:
                    continue

                penalty = math.log10((s + 1) * p)
                evidence = float(matched_digits) - penalty

                raw_expected = (cycle * ((tail_len // p) + 2))[:tail_len]
                if frac_part[s:] != raw_expected:
                    evidence -= 0.15

                if evidence > best_evidence:
                    best_evidence = evidence
                    best_prefix = prefix
                    best_cycle = cycle
                    best_reps = reps

    return (best_prefix, best_cycle, best_reps, best_evidence)


def estimate_rational_probability(
    value: NumberLike,
    decimals: int = 10,
    mode: PrecisionMode = "round",
) -> Tuple[float, Decimal, str, str, str, float, float]:
    """Estimerer P(rasjonalt/repeterende) for én tallverdi."""
    processed = adjust_precision(value, decimals=decimals, mode=mode)
    formatted = format_fixed_decimal(processed, decimals)

    prefix, cycle, reps, evidence = detect_repeating_pattern(
        processed, decimals=decimals, mode=mode
    )

    base_logit = -0.18 * float(decimals) - 0.10 * math.log1p(float(decimals))

    if evidence > 0.0:
        logit = base_logit + 1.35 * evidence
    else:
        logit = base_logit

    p_rat = _sigmoid(logit)
    p_rat = max(0.005, min(0.995, p_rat))
    return (p_rat, processed, formatted, prefix, cycle, reps, evidence)


def _describe_pattern(
    prefix: str,
    cycle: str,
    reps: float,
    evidence: float,
    decimals: int,
) -> str:
    if decimals == 0:
        return "Heltall (0 desimaler)"
    if evidence <= 0.25 or not cycle:
        return "Ingen tydelig repetisjon"
    if cycle == "0":
        if not prefix:
            return f"Eksakt heltall ({int(reps)} nuller)"
        return f"Avsluttende desimal ({int(reps)} nuller)"
    pref_txt = f"prefiks '{prefix}', " if prefix else ""
    return f"Repeterende '{cycle}' ({pref_txt}periode {len(cycle)}, {reps:.1f}x)"


def analyze_sensor_data_detailed(
    sensor_data: Iterable[Tuple[NumberLike, NumberLike]],
    precision: int = 10,
    mode: PrecisionMode = "round",
) -> List[PatternAnalysisResult]:
    """Analyserer en sekvens av (x, y)-sensordata og returnerer detaljerte resultater."""
    results: List[PatternAnalysisResult] = []
    for x_raw, y_raw in sensor_data:
        x_dec = to_decimal(x_raw)
        y_dec_raw = to_decimal(y_raw)
        p_rat, y_proc, y_fmt, prefix, cycle, reps, ev = estimate_rational_probability(
            y_dec_raw, decimals=precision, mode=mode
        )
        p_irr = round(1.0 - p_rat, 6)
        p_rat = round(p_rat, 6)
        desc = _describe_pattern(prefix, cycle, reps, ev, precision)
        results.append(
            PatternAnalysisResult(
                x=float(x_dec),
                y_raw=float(y_dec_raw),
                y_processed=y_proc,
                y_formatted=y_fmt,
                p_rational=p_rat,
                p_irrational=p_irr,
                detected_prefix=prefix,
                detected_cycle=cycle if ev > 0.25 else "",
                period=len(cycle) if (ev > 0.25 and cycle) else 0,
                repetitions=round(reps, 2) if ev > 0.25 else 0.0,
                evidence_score=round(ev, 3),
                pattern_description=desc,
            )
        )
    return results


def analyze_sensor_data(
    sensor_data: Iterable[Tuple[NumberLike, NumberLike]],
    precision: int = 10,
    mode: PrecisionMode = "round",
    probability_target: ProbabilityTarget = "rational",
) -> List[Tuple[float, float, float]]:
    """Kjernefunksjon som tar inn (x, y)-sensordata og returnerer [(x, y, sannsynlighet), ...]."""
    detailed = analyze_sensor_data_detailed(sensor_data, precision=precision, mode=mode)
    return [item.as_tuple(target=probability_target) for item in detailed]


def filter_by_probability(
    data: Sequence[Union[Tuple[float, float, float], PatternAnalysisResult]],
    min_probability: float = 0.5,
    max_probability: float = 1.0,
    target: ProbabilityTarget = "rational",
) -> List[Union[Tuple[float, float, float], PatternAnalysisResult]]:
    """Filtrerer analyserte resultater basert på sannsynlighetsintervall [min, max]."""
    if not (0.0 <= min_probability <= max_probability <= 1.0):
        raise ValueError(
            "Sannsynlighetsgrenser må oppfylle 0.0 <= min_probability <= max_probability <= 1.0."
        )

    filtered: List[Union[Tuple[float, float, float], PatternAnalysisResult]] = []
    for item in data:
        if isinstance(item, PatternAnalysisResult):
            prob = item.p_rational if target == "rational" else item.p_irrational
        else:
            prob = float(item[2])
        if min_probability <= prob <= max_probability:
            filtered.append(item)
    return filtered
