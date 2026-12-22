"""Enhetstester for presisjon, mønsteranalyse, filtrering og uttrykksevaluering."""

import unittest
from decimal import Decimal

from analyzer import (
    ExpressionError,
    adjust_precision,
    analyze_sensor_data,
    analyze_sensor_data_detailed,
    evaluate_expression,
    filter_by_probability,
    generate_function_data,
)


class TestPrecision(unittest.TestCase):
    def test_round_vs_truncate(self) -> None:
        val = Decimal("0.6666666666")
        self.assertEqual(adjust_precision(val, 4, "round"), Decimal("0.6667"))
        self.assertEqual(adjust_precision(val, 4, "truncate"), Decimal("0.6666"))

    def test_negative_zero_normalized(self) -> None:
        self.assertEqual(str(adjust_precision("-0.0001", 2, "truncate")), "0.00")


class TestPatternDetector(unittest.TestCase):
    def test_rational_patterns_high_probability(self) -> None:
        samples = [
            (0, Decimal("5.0")),
            (1, Decimal("0.25")),
            (2, evaluate_expression("1/3", 0)),
            (3, evaluate_expression("2/3", 0)),
            (4, evaluate_expression("1/6", 0)),
            (5, evaluate_expression("1/7", 0)),
            (6, evaluate_expression("3/11", 0)),
        ]
        results = analyze_sensor_data(samples, precision=12, mode="round", probability_target="rational")
        self.assertEqual(len(results), len(samples))
        for x, y, prob in results:
            self.assertGreater(prob, 0.90, f"Forventet høy rasjonal sannsynlighet for x={x}, y={y}")

    def test_irrational_numbers_low_rational_probability(self) -> None:
        samples = [
            (0, evaluate_expression("pi", 0)),
            (1, evaluate_expression("sqrt(2)", 0)),
            (2, evaluate_expression("e", 0)),
            (3, evaluate_expression("sin(1)", 0)),
        ]
        results_rat = analyze_sensor_data(samples, precision=12, mode="round", probability_target="rational")
        results_irr = analyze_sensor_data(samples, precision=12, mode="round", probability_target="irrational")
        for (_, _, p_rat), (_, _, p_irr) in zip(results_rat, results_irr):
            self.assertLess(p_rat, 0.15)
            self.assertGreater(p_irr, 0.85)
            self.assertAlmostEqual(p_rat + p_irr, 1.0, places=5)

    def test_truncate_mode_detects_repeating(self) -> None:
        samples = [(0, evaluate_expression("2/3", 0)), (1, evaluate_expression("1/7", 0))]
        res = analyze_sensor_data(samples, precision=12, mode="truncate", probability_target="rational")
        self.assertGreater(res[0][2], 0.95)
        self.assertGreater(res[1][2], 0.95)

    def test_filter_by_probability(self) -> None:
        raw, _ = generate_function_data("sqrt(x)", 0, 9, num_points=10)
        tuples = analyze_sensor_data(raw, precision=10, mode="round", probability_target="rational")
        high = filter_by_probability(tuples, min_probability=0.80, max_probability=1.0)
        xs = [int(round(t[0])) for t in high]
        self.assertEqual(xs, [0, 1, 4, 9])

    def test_detailed_result_fields(self) -> None:
        detailed = analyze_sensor_data_detailed([(1, evaluate_expression("1/7", 0))], precision=12)
        self.assertEqual(detailed[0].detected_cycle, "142857")
        self.assertEqual(detailed[0].period, 6)


class TestExpressionEvaluator(unittest.TestCase):
    def test_safe_expression_generation(self) -> None:
        pts, skipped = generate_function_data("1 / x", -2, 2, num_points=5, skip_invalid=True)
        self.assertEqual(skipped, 1)
        self.assertEqual(len(pts), 4)

    def test_disallows_unsafe_code(self) -> None:
        with self.assertRaises(ExpressionError):
            evaluate_expression("__import__('os').system('echo hi')", 1)


if __name__ == "__main__":
    unittest.main()
