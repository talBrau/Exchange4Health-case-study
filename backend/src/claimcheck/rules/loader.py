"""YAML → rule sets. Anything wrong stops the load: a rule is never skipped or guessed.

    config/rules/<payer>/payer.yaml   documents, priority order, active version
    config/rules/<payer>/v<n>.yaml    one complete rule set
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from claimcheck.domain import DenialCode, DocumentKind, Rule, RuleSet, SourceDocument
from claimcheck.rules.validation import conflicts, priority_problems, settings_problems, source_problems


class RuleError(ValueError):
    """The rules cannot be used. The message lists every problem."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DocumentEntry(_Strict):
    id: str
    """The file name without `.md`."""
    kind: DocumentKind
    title: str


class PayerFile(_Strict):
    documents: list[DocumentEntry]
    priority: list[DenialCode]
    active_version: int | None = None
    """None: the latest."""


class VersionFile(_Strict):
    rules: list[Rule]


@dataclass(frozen=True)
class PayerRules:
    payer_id: str
    documents: dict[str, SourceDocument]
    versions: dict[int, RuleSet]
    active: RuleSet


def load_payers(
    rules_dir: Path, documents_dir: Path, past_remarks: Mapping[str, str | None]
) -> dict[str, PayerRules]:
    """`past_remarks`: every past claim's id, and the payer's remark on it if any. Only used to check sources."""
    return {
        folder.name: load_payer(folder, documents_dir, past_remarks)
        for folder in sorted(rules_dir.iterdir())
        if folder.is_dir()
    }


def load_payer(folder: Path, documents_dir: Path, past_remarks: Mapping[str, str | None]) -> PayerRules:
    payer_id = folder.name
    config = _read(folder / "payer.yaml", PayerFile)
    documents = {
        d.id: SourceDocument(
            document_id=d.id,
            kind=d.kind,
            payer_id=payer_id,
            title=d.title,
            text=(documents_dir / f"{d.id}.md").read_text(encoding="utf-8"),
        )
        for d in config.documents
    }
    versions = {}
    for path in folder.glob("v*.yaml"):
        version = int(path.stem.removeprefix("v"))
        rules = _read(path, VersionFile).rules
        rule_set = RuleSet(payer_id=payer_id, version=version, priority=config.priority, rules=rules)
        problems = validate(rule_set, documents, past_remarks)
        if problems:
            raise RuleError(f"{path}:\n" + "\n".join(problems))
        versions[version] = rule_set
    active = max(versions, default=None) if config.active_version is None else config.active_version
    if active not in versions:
        raise RuleError(f"{folder}: no rule set version {active}")
    return PayerRules(payer_id, documents, versions, versions[active])


def validate(
    rule_set: RuleSet, documents: dict[str, SourceDocument], past_remarks: Mapping[str, str | None]
) -> list[str]:
    problems = priority_problems(rule_set)
    for rule in rule_set.rules:
        problems += settings_problems(rule) + source_problems(rule, documents, past_remarks)
    # Conflicts need readable settings.
    return problems or conflicts(rule_set.rules)


def _read[M: BaseModel](path: Path, model: type[M]) -> M:
    raw: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    try:
        return model.model_validate(raw)
    except ValidationError as e:
        raise RuleError(f"{path}: {e}") from e
