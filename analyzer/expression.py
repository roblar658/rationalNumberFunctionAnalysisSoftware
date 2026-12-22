"""Sikker matematisk uttrykksevaluator med høy Decimal-presisjon.

Bruker AST-parsing (ingen usikker eval) og beregner funksjoner med høy
presisjon (~36 sifre) slik at f.eks. 1/7, pi*x, sqrt(x) og sin(x) beholder
nøyaktige sifre før trunkering/avrunding i analysepipelinen.
"""

from __future__ import annotations

import ast
import math
from decimal import Decimal, DivisionByZero, InvalidOperation, localcontext
from typing import Callable, Dict, List, Tuple

WORK_PREC = 36

DECIMAL_PI = Decimal("3.1415926535897932384626433832795028841972")
DECIMAL_E = Decimal("2.7182818284590452353602874713526624977572")
DECIMAL_TAU = DECIMAL_PI * Decimal(2)


def _dec_sin(x: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = WORK_PREC + 6
        x = x % DECIMAL_TAU
        if x > DECIMAL_PI:
            x -= DECIMAL_TAU
        term = x
        total = x
        x2 = x * x
        n = 1
        eps = Decimal(10) ** (-(WORK_PREC + 2))
        while abs(term) > eps and n < 200:
            term = -term * x2 / Decimal((2 * n) * (2 * n + 1))
            total += term
            n += 1
        return +total


def _dec_cos(x: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = WORK_PREC + 6
        x = x % DECIMAL_TAU
        if x > DECIMAL_PI:
            x -= DECIMAL_TAU
        term = Decimal(1)
        total = Decimal(1)
        x2 = x * x
        n = 1
        eps = Decimal(10) ** (-(WORK_PREC + 2))
        while abs(term) > eps and n < 200:
            term = -term * x2 / Decimal((2 * n - 1) * (2 * n))
            total += term
            n += 1
        return +total


def _dec_tan(x: Decimal) -> Decimal:
    c = _dec_cos(x)
    if abs(c) < Decimal("1e-30"):
        raise ValueError("tan(x) er udefinert nær asymptote.")
    return _dec_sin(x) / c


def _dec_sqrt(x: Decimal) -> Decimal:
    if x < 0:
        raise ValueError("Kvadratrot av negativt tall er ikke et reelt tall.")
    with localcontext() as ctx:
        ctx.prec = WORK_PREC
        return x.sqrt()


def _dec_exp(x: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = WORK_PREC
        return x.exp()


def _dec_ln(x: Decimal) -> Decimal:
    if x <= 0:
        raise ValueError("Logaritme krever positivt argument.")
    with localcontext() as ctx:
        ctx.prec = WORK_PREC
        return x.ln()


def _dec_log10(x: Decimal) -> Decimal:
    if x <= 0:
        raise ValueError("log10 krever positivt argument.")
    with localcontext() as ctx:
        ctx.prec = WORK_PREC
        return x.log10()


def _dec_floor(x: Decimal) -> Decimal:
    return Decimal(math.floor(x))


def _dec_ceil(x: Decimal) -> Decimal:
    return Decimal(math.ceil(x))


def _dec_pow(a: Decimal, b: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = WORK_PREC
        if a < 0 and b != int(b):
            raise ValueError("Negativt grunntall med ikke-heltallig eksponent.")
        if b == int(b):
            return a ** int(b)
        if a == 0:
            if b <= 0:
                raise ValueError("0 opphøyd i <= 0 er udefinert.")
            return Decimal(0)
        return (b * a.ln()).exp()


ALLOWED_FUNCTIONS: Dict[str, Callable[..., Decimal]] = {
    "sin": _dec_sin,
    "cos": _dec_cos,
    "tan": _dec_tan,
    "asin": lambda v: Decimal(str(math.asin(float(v)))),
    "acos": lambda v: Decimal(str(math.acos(float(v)))),
    "atan": lambda v: Decimal(str(math.atan(float(v)))),
    "sqrt": _dec_sqrt,
    "exp": _dec_exp,
    "ln": _dec_ln,
    "log": _dec_ln,
    "log10": _dec_log10,
    "abs": lambda v: abs(v),
    "floor": _dec_floor,
    "ceil": _dec_ceil,
    "round": lambda v: v.to_integral_value(),
    "pow": _dec_pow,
    "min": lambda a, b: min(a, b),
    "max": lambda a, b: max(a, b),
}

ALLOWED_CONSTANTS: Dict[str, Decimal] = {
    "pi": DECIMAL_PI,
    "e": DECIMAL_E,
    "tau": DECIMAL_TAU,
    "phi": (Decimal(1) + _dec_sqrt(Decimal(5))) / Decimal(2),
}


class ExpressionError(ValueError):
    """Feil ved parsing eller evaluering av matematisk funksjonsuttrykk."""


def _eval_node(node: ast.AST, x_val: Decimal) -> Decimal:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, x_val)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return Decimal(str(node.value))
        raise ExpressionError(f"Ugyldig konstant i uttrykk: {node.value!r}")

    if isinstance(node, ast.Name):
        name = node.id.lower()
        if name == "x":
            return x_val
        if name in ALLOWED_CONSTANTS:
            return ALLOWED_CONSTANTS[name]
        raise ExpressionError(f"Ukjent variabel eller konstant: '{node.id}'")

    if isinstance(node, ast.UnaryOp):
        operand = _eval_node(node.operand, x_val)
        if isinstance(node.op, ast.UAdd):
            return +operand
        if isinstance(node.op, ast.USub):
            return -operand
        raise ExpressionError("Ustøttet unær operator.")

    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, x_val)
        right = _eval_node(node.right, x_val)
        with localcontext() as ctx:
            ctx.prec = WORK_PREC
            try:
                if isinstance(node.op, ast.Add):
                    return left + right
                if isinstance(node.op, ast.Sub):
                    return left - right
                if isinstance(node.op, ast.Mult):
                    return left * right
                if isinstance(node.op, ast.Div):
                    if right == 0:
                        raise ZeroDivisionError("Divisjon med null.")
                    return left / right
                if isinstance(node.op, ast.FloorDiv):
                    if right == 0:
                        raise ZeroDivisionError("Heltallsdivisjon med null.")
                    return left // right
                if isinstance(node.op, ast.Mod):
                    if right == 0:
                        raise ZeroDivisionError("Modulo med null.")
                    return left % right
                if isinstance(node.op, ast.Pow):
                    return _dec_pow(left, right)
            except (DivisionByZero, ZeroDivisionError) as exc:
                raise ExpressionError("Divisjon med null i uttrykket.") from exc
            except (InvalidOperation, ValueError) as exc:
                raise ExpressionError(f"Matematisk feil: {exc}") from exc
        raise ExpressionError("Ustøttet binær operator.")

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ExpressionError("Kun enkle funksjonskall som sin(x) er tillatt.")
        func_name = node.func.id.lower()
        if func_name not in ALLOWED_FUNCTIONS:
            allowed = ", ".join(sorted(ALLOWED_FUNCTIONS.keys()))
            raise ExpressionError(
                f"Ukjent funksjon '{node.func.id}'. Tillatte funksjoner: {allowed}"
            )
        if node.keywords:
            raise ExpressionError("Nøkkelordargumenter støttes ikke i uttrykk.")
        args = [_eval_node(arg, x_val) for arg in node.args]
        try:
            return ALLOWED_FUNCTIONS[func_name](*args)
        except TypeError as exc:
            raise ExpressionError(
                f"Feil antall argumenter til '{func_name}'."
            ) from exc
        except (ValueError, InvalidOperation, ZeroDivisionError) as exc:
            raise ExpressionError(f"Feil i {func_name}(...): {exc}") from exc

    raise ExpressionError(f"Ustøttet uttrykkselement: {type(node).__name__}")


def compile_expression(expr: str) -> ast.Expression:
    """Parser og validerer et matematisk uttrykk som funksjon av x."""
    cleaned = expr.strip().replace("^", "**")
    if not cleaned:
        raise ExpressionError("Funksjonsuttrykket kan ikke være tomt.")
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(f"Syntaksfeil i uttrykket: {exc.msg}") from exc
    return tree


def evaluate_expression(expr: str, x_value: Decimal | float | int) -> Decimal:
    """Evaluerer uttrykket for én x-verdi med høy Decimal-presisjon."""
    tree = compile_expression(expr)
    x_dec = x_value if isinstance(x_value, Decimal) else Decimal(str(x_value))
    with localcontext() as ctx:
        ctx.prec = WORK_PREC
        return _eval_node(tree, x_dec)


def generate_function_data(
    expr: str,
    x_start: float | Decimal,
    x_end: float | Decimal,
    num_points: int = 40,
    skip_invalid: bool = True,
) -> Tuple[List[Tuple[Decimal, Decimal]], int]:
    """Genererer (x, y)-verdier fra et matematisk funksjonsuttrykk."""
    if num_points < 2:
        raise ExpressionError("Antall punkter må være minst 2.")
    start_d = x_start if isinstance(x_start, Decimal) else Decimal(str(x_start))
    end_d = x_end if isinstance(x_end, Decimal) else Decimal(str(x_end))
    if start_d >= end_d:
        raise ExpressionError("Startverdi (x min) må være mindre enn sluttverdi (x maks).")

    tree = compile_expression(expr)
    data: List[Tuple[Decimal, Decimal]] = []
    skipped = 0

    with localcontext() as ctx:
        ctx.prec = WORK_PREC
        step = (end_d - start_d) / Decimal(num_points - 1)
        for i in range(num_points):
            x_val = end_d if i == num_points - 1 else start_d + step * Decimal(i)
            try:
                y_val = _eval_node(tree, x_val)
                if y_val.is_nan() or y_val.is_infinite():
                    raise ExpressionError("Ikke-endelig verdi.")
                data.append((x_val, y_val))
            except ExpressionError:
                if skip_invalid:
                    skipped += 1
                else:
                    raise

    if not data:
        raise ExpressionError(
            "Ingen gyldige punkter kunne beregnes i det valgte x-intervallet."
        )
    return data, skipped
