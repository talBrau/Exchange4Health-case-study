"""Compares predictions with what the payers decided. The only component that looks at results and outcomes together."""

from claimcheck.evaluation.backtest import HELD_OUT_FROM, Case, HeldOutError, make_cases
from claimcheck.evaluation.report import format_report

__all__ = ["HELD_OUT_FROM", "Case", "HeldOutError", "format_report", "make_cases"]
