"""A proposal as a person reads it: one change per subject, in sentences. Decides nothing and changes nothing."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from claimcheck.authoring.checks import apply, overlap, uncovered
from claimcheck.domain import Rule, RuleEnd, RuleProposal, RuleSet
from claimcheck.rules import settings_problems
from claimcheck.rules import wording as w
from claimcheck.service.hints import add_notes, end_notes
from claimcheck.service.shapes import AffectedClaim, Change, ChangeEdit, ChangePart, Note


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


def changes(proposal: RuleProposal, by_ai: RuleProposal, current: RuleSet) -> list[Change]:
    old = {r.rule_id: r for r in current.rules}
    result = apply(proposal, current)
    ai_adds = {r.rule_id: r for r in by_ai.adds}
    ai_ends = {e.rule_id: e for e in by_ai.ends}
    shown = []
    for group in _groups(proposal, old):
        ai = _Group([ai_ends[e.rule_id] for e in group.ends], [ai_adds[r.rule_id] for r in group.adds], old)
        days = group.first_days()
        one_date = len(days) == 1 and all(_next_day(e.effective_to) for e in group.ends)
        notes = [n for end, o in zip(group.ends, ai.ends, strict=True) for n in end_notes(end, o)]
        for add, o in zip(group.adds, ai.adds, strict=True):
            notes += add_notes(add, o, start_follows=group.stays(add))
        shown.append(
            Change(
                adds=[r.rule_id for r in group.adds],
                ends=[e.rule_id for e in group.ends],
                parts=_parts(group, one_date),
                one_date=one_date,
                effective_from=days.pop() if one_date else None,
                gaps=_gaps(group, result),
                notes=_once(notes),
                edits=_edits(group, ai),
                fields=_fields(group, ai),
            )
        )
    return shown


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
    """Settings that cannot be read (being edited) are taken to overlap: the checks say what is wrong."""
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
            label=w.scope_label(add) if _valid(add) else "",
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
                label=w.scope_label(rule) if rule and _valid(rule) else "",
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


def _fields(group: _Group, ai: _Group) -> list[str]:
    """Settings that differ between the rules of the change. What the AI wrote counts, to be able to change back."""
    replaced = [group.old[e.rule_id] for e in group.ends if e.rule_id in group.old]
    names = list(dict.fromkeys(k for r in [*group.adds, *ai.adds] for k in r.settings))
    if not replaced:
        return names
    rules = [*replaced, *group.adds, *ai.adds]
    return [n for n in names if any(r.settings.get(n) != rules[0].settings.get(n) for r in rules)]


def _edits(group: _Group, ai: _Group) -> list[ChangeEdit]:
    found: list[ChangeEdit] = []

    def compare(label: str, before: object, now: object) -> None:
        if before != now:
            found.append(ChangeEdit(label=label, original=_said(before), current=_said(now)))

    now_days, ai_days = group.first_days(), ai.first_days()
    together = len(now_days) == len(ai_days) == 1
    if together:
        compare("Start date", ai_days.pop(), now_days.pop())
    for add, o in zip(group.adds, ai.adds, strict=True):
        of = f" ({w.scope_label(add)})" if len(group.adds) > 1 and _valid(add) else ""
        for name in dict.fromkeys([*o.settings, *add.settings]):
            compare(_setting_label(name) + of, o.settings.get(name), add.settings.get(name))
        if not together:
            compare(f"Start date{of}", o.effective_from, add.effective_from)
        compare(f"Last day{of}", o.effective_to, add.effective_to)
    if not together:
        for end, original in zip(group.ends, ai.ends, strict=True):
            compare("Last day of the old rule", original.effective_to, end.effective_to)
    return found


def _setting_label(name: str) -> str:
    return "Days" if name == "when" else name.replace("_", " ").capitalize()


def _said(value: object) -> str | None:
    return w.day(value) if isinstance(value, date) else None if value is None else str(value)


def _once(notes: Iterable[Note]) -> list[Note]:
    return list({(n.text, n.quote): n for n in notes}.values())
