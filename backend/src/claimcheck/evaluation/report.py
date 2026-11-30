"""The backtest as markdown tables."""

from collections.abc import Iterable, Sequence

from claimcheck.domain import DenialCode
from claimcheck.evaluation.backtest import Case, Score, mismatches, priority_evidence


def format_report(cases: list[Case]) -> str:
    return "\n\n".join(
        [
            "## Per payer\n\n" + _per_payer(cases),
            "## Per code\n\n" + _per_code(cases),
            "## Mismatch groups\n\n" + _mismatches(cases),
            "## Which code is reported when several apply\n\n" + _priority(cases),
        ]
    )


def _per_payer(cases: list[Case]) -> str:
    groups = [(payer, [c for c in cases if c.claim.payer_id == payer]) for payer in _payers(cases)]
    rows = []
    for name, group in [*groups, ("All", cases)]:
        s = Score.of(group)
        rows.append([
            name,
            s.claims,
            _share(s.status_right, s.claims),
            _share(s.flags_right, s.flags),
            _share(s.flags_right, s.denials),
            s.no_reason,
            _share(s.flags_right, s.denials - s.no_reason),
            _share(s.code_right, s.flags_right),
        ])
    return _table(
        [
            "Payer",
            "Claims",
            "Paid/denied right",
            "Flags right",
            "Denials caught",
            "D99 without a reason",
            "Caught, without those",
            "Code right, of denials caught",
        ],
        rows,
    )


def _per_code(cases: list[Case]) -> str:
    rows = []
    for code in DenialCode:
        for no_reason in (False, True) if code == DenialCode.D99 else (False,):
            actual = [c for c in cases if c.outcome.denial_code == code and c.no_reason == no_reason]
            predicted = [] if no_reason else [c for c in cases if c.result.predicted_denial_code == code]
            label = f"{code}" if code != DenialCode.D99 else f"D99 {'without' if no_reason else 'with'} a reason"
            rows.append([
                label,
                len(actual),
                sum(c.flagged for c in actual),
                sum(c.code_right for c in actual),
                len(predicted),
                sum(c.denied for c in predicted),
            ])
    return _table(
        ["Code", "Denied with it", "Caught", "With the right code", "We predicted it", "Of those, denied"], rows
    )


def _mismatches(cases: list[Case]) -> str:
    groups = sorted(mismatches(cases).items(), key=lambda g: (-len(g[1]), g[0]))
    rows = [
        [*key, len(ids), ", ".join(sorted(ids)[:3]) + (" …" if len(ids) > 3 else "")] for key, ids in groups
    ]
    return _table(["Payer", "We said", "Payer said", "Remark", "Claims", "Examples"], rows)


def _priority(cases: list[Case]) -> str:
    pairs = priority_evidence(cases)
    rows = [
        [payer, reported, other, count, pairs[payer, other, reported]]
        for (payer, reported, other), count in sorted(pairs.items())
    ]
    return _table(["Payer", "Reported", "Over", "Claims", "The other way round"], rows)


def _payers(cases: list[Case]) -> list[str]:
    return sorted({c.claim.payer_id for c in cases})


def _share(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.1%})" if whole else "–"


def _table(header: Sequence[object], rows: Iterable[Sequence[object]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)
