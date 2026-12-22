"""Presisjons- og trunkerings-/avrundingsmodul for sensordata."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP, localcontext
from typing import Iterable, List, Literal, Tuple, Union

NumberLike = Union[int, float, str, Decimal]
PrecisionMode = Literal["round", "truncate"]


def to_decimal(value: NumberLike) -> Decimal:
    """Konverterer et tall (int, float, str eller Decimal) trygt til Decimal.

    For float brukes str(value) slik at f.eks. 0.1 blir eksakt Decimal('0.1')
    i stedet for binær støy som 0.10000000000000000555...
    """
    if isinstance(value, Decimal):
        if value.is_nan() or value.is_infinite():
            raise ValueError(f"Ugyldig tallverdi (NaN/Inf): {value}")
        return value
    if isinstance(value, bool):
        raise ValueError("Boolsk verdi er ikke et gyldig sensortall.")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError(f"Ugyldig flyttallsverdi (NaN/Inf): {value}")
        return Decimal(str(value))
    if isinstance(value, str):
        cleaned = value.strip().replace(",", ".")
        try:
            d = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"Kan ikke tolke '{value}' som tall.") from exc
        if d.is_nan() or d.is_infinite():
            raise ValueError(f"Ugyldig tallverdi: {value}")
        return d
    raise TypeError(f"Ustøttet datatype for tallverdi: {type(value).__name__}")


def adjust_precision(
    value: NumberLike,
    decimals: int = 10,
    mode: PrecisionMode = "round",
) -> Decimal:
    """Justerer desimalpresisjon ved enten avrunding eller trunkering.

    Args:
        value: Inngangsverdi.
        decimals: Antall desimaler (0–28).
        mode: 'round' (standard avrunding) eller 'truncate' (trunkering mot 0).

    Returns:
        Decimal med nøyaktig `decimals` desimaler.
    """
    if decimals < 0 or decimals > 28:
        raise ValueError("Antall desimaler må være mellom 0 og 28.")

    dec_val = to_decimal(value)
    rounding_rule = ROUND_HALF_UP if mode == "round" else ROUND_DOWN
    quantizer = Decimal(1).scaleb(-decimals)

    with localcontext() as ctx:
        ctx.prec = max(40, decimals + 20)
        result = dec_val.quantize(quantizer, rounding=rounding_rule)
        if result == 0:
            result = Decimal(0).quantize(quantizer)
        return result


def format_fixed_decimal(value: Decimal, decimals: int) -> str:
    """Formaterer en Decimal som fast-punkt desimalstreng uten eksponentnotasjon."""
    with localcontext() as ctx:
        ctx.prec = max(40, decimals + 20)
        q = Decimal(1).scaleb(-decimals)
        quantized = value.quantize(q, rounding=ROUND_HALF_UP)
        if quantized == 0:
            quantized = Decimal(0).quantize(q)
        return f"{quantized:f}"


def preprocess_sensor_data(
    sensor_data: Iterable[Tuple[NumberLike, NumberLike]],
    decimals: int = 10,
    mode: PrecisionMode = "round",
    adjust_x: bool = False,
) -> List[Tuple[Decimal, Decimal]]:
    """Preprosesserer en sekvens av (x, y)-sensordata med valgt presisjon."""
    processed: List[Tuple[Decimal, Decimal]] = []
    for x_raw, y_raw in sensor_data:
        x_dec = adjust_precision(x_raw, decimals, mode) if adjust_x else to_decimal(x_raw)
        y_dec = adjust_precision(y_raw, decimals, mode)
        processed.append((x_dec, y_dec))
    return processed
