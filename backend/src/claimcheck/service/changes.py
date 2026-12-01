"""A proposal as a person reads it: one change per subject, in sentences. Decides nothing and changes nothing."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from claimcheck.authoring.checks import apply, overlap, uncovered
from claimcheck.domain import Rule, RuleEnd, RuleProposal, RuleSet, SourceDocument
from claimcheck.rules import settings_problems
from claimcheck.rules import wording as w
from claimcheck.service.shapes import AffectedClaim, Change, ChangePart


@dataclass(frozen=True)
class _Group:
    ends: list[RuleEnd]
    adds: list[Rule]
    old: Mapping[str, Rule]
    """The payer's rules so far."""

    def replaces(self, add: Rule) -> list[tuple[Rule, RuleEnd]]:
        known = [(self.old[e.rule_id], e) for e in self.ends if e.rule_id in self.old]
        return [(rule, e) for rule, e in known if _related(rule, add)]

    def stays(self, add: Rule) -> bool:
        """Nothing changes for the claims this rule is for, and code can show it."""
        for rule, end in self.replaces(add):
            if (
                _valid(rule)
                and _valid(add)
                and w.requirement(add) == w.requirement(rule)
                and add.denial_code == rule.denial_code
                and w.slots(add) <= w.slots(rule)
                and add.effective_from == _next_day(end.effective_to)
                and add.effective_to == rule.effective_to
            ):
                return True
        return False

    def first_days(self) -> set[date | None]:
        """More than one: the dates do not line up."""
        return {a.effective_from for a in self.adds} | {_next_day(e.effective_to) for e in self.ends}


def changes(proposal: RuleProposal, current: RuleSet) -> list[Change]:
    old = {r.rule_id: r for r in current.rules}
    result = apply(proposal, current)
    shown = []
    for group in _groups(proposal, old):
        days = group.first_days()
        one_date = len(days) == 1 and all(_next_day(e.effective_to) for e in group.ends)
        shown.append(
            Change(
                parts=_parts(group, one_date),
                one_date=one_date,
                effective_from=days.pop() if one_date else None,
                gaps=_gaps(group, result),
            )
        )
    return shown


def existing(document: SourceDocument, current: RuleSet) -> list[str]:
    """Rules the payer already has whose source sentence is in the document. Markup and line breaks may differ:
    a bulletin is often pasted."""
    text = _plain(document.text)
    rules = [r for r in current.rules if r.source.quote and not r.effective_to and _plain(r.source.quote) in text]
    return [w.needs(r) + (f" From {w.day(r.effective_from)}." if r.effective_from else "") for r in rules]


def _plain(text: str) -> str:
    return " ".join(text.replace("*", "").split())


def effect(affected: list[AffectedClaim]) -> str:
    """Every claim is counted once. Worse comes before better: a new problem is said, also if another one is gone."""
    ready = stopped = new = left = fix = 0
    for a in affected:
        before, after = set(a.before), set(a.after)
        ready += bool(before and not after)
        stopped += bool(after and not before)
        new += bool(before and after - before)
        left += bool(after and after < before)
        fix += before == after
    counts = [
        _count(ready, "becomes ready", "become ready"),
        _count(stopped, "was ready and now has a problem", "were ready and now have a problem"),
        _count(new, "gets a new problem", "get new problems"),
        _count(left, "has another problem", "have another problem"),
        _count(fix, "gets a different suggested fix", "get a different suggested fix"),
    ]
    if not affected:
        return "No open claims change."
    total = _count(len(affected), "open claim", "open claims")
    return f"{total}. {', '.join(c for c in counts if c)}."


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}" if n else ""


def _groups(proposal: RuleProposal, old: Mapping[str, Rule]) -> list[_Group]:
    groups = [_Group([end], [], old) for end in proposal.ends]
    for add in proposal.adds:
        joined = [g for g in groups if g.replaces(add)]
        ends = [e for g in joined for e in g.ends]
        adds = [a for g in joined for a in g.adds]
        rest = [g for g in groups if not any(g is j for j in joined)]
        groups = [*rest, _Group(ends, [*adds, add], old)]
    # What the bulletin says first, comes first.
    order = [r.rule_id for r in proposal.adds] + [e.rule_id for e in proposal.ends]
    return sorted(groups, key=lambda g: min(order.index(i) for i in _ids(g)))


def _ids(group: _Group) -> list[str]:
    return [*(r.rule_id for r in group.adds), *(e.rule_id for e in group.ends)]


def _related(rule: Rule, add: Rule) -> bool:
    """Settings that cannot be read are taken to overlap: the checks say what is wrong."""
    return rule.type == add.type and (not _valid(rule) or not _valid(add) or overlap(rule, add))


def _valid(rule: Rule) -> bool:
    return not settings_problems(rule)


def _next_day(d: date) -> date | None:
    return d + timedelta(days=1) if d < date.max else None


def _parts(group: _Group, one_date: bool) -> list[ChangePart]:
    new: list[ChangePart] = []
    same: list[ChangePart] = []
    ended: list[ChangePart] = []
    staying = [a for a in group.adds if group.stays(a)]
    kept = {r.rule_id for a in staying for r, _ in group.replaces(a)}
    for add in group.adds:
        stays = add in staying
        if not _valid(add):
            text = "A value cannot be read."
        elif stays and len(staying) < len(group.adds):
            text = w.stays(add)
        elif stays:
            text = f"{w.needs(add).removesuffix('.')}, as before."
        else:
            replaced = [r for r, _ in group.replaces(add) if _valid(r) and r.rule_id not in kept]
            text = w.needs(add, [r for r in replaced if w.requirement(r) != w.requirement(add)])
        part = ChangePart(
            rule_id=add.rule_id,
            kind="stays" if stays else "new",
            text=text,
            effective_from=add.effective_from,
            effective_to=add.effective_to,
        )
        (same if stays else new).append(part)
    for end in group.ends:
        rule = group.old.get(end.rule_id)
        if group.adds and one_date:
            continue
        if rule is None:
            text = f"{end.rule_id} is not a rule of this payer."
        elif not _valid(rule):
            text = f"{end.rule_id} ends."
        else:
            text = w.needs(rule) if group.adds else w.no_longer(rule)
        ended.append(
            ChangePart(
                rule_id=end.rule_id,
                kind="ended",
                text=text,
                effective_from=None,
                effective_to=end.effective_to,
            )
        )
    return [*ended, *new, *same]


def _gaps(group: _Group, result: RuleSet) -> list[str]:
    """Per kind of claim, unlike the `no_gap` check, which counts replacements for part of the claims together."""
    if not group.adds or not all(_valid(r) for r in result.rules):
        return []
    found = []
    for end in group.ends:
        rule = group.old.get(end.rule_id)
        if rule is None:
            continue
        periods: dict[tuple[date, date], set[w.Slot]] = {}
        for slot in sorted(w.slots(rule)):
            others = [r for r in result.rules if r.type == rule.type and r.rule_id != rule.rule_id]
            covering = [r for r in others if slot in w.slots(r)]
            for period in uncovered(end.effective_to, rule.effective_to or date.max, covering):
                periods.setdefault(period, set()).add(slot)
        found += [w.gap(rule, frozenset(missing), *period) for period, missing in periods.items()]
    return found
