"""Rule files on disk: a full copy with one more version, or with later versions left out.

The committed `config/rules` is never written. The app's own copies live beside its database, in
`<database name>.rules/<n>`: n is how many proposals were approved (0: where a demo starts).
Each folder is complete and never changed once in use, so switching folders is the only step that counts.
"""

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from claimcheck.domain import Rule, RuleSet, SourceDocument


@dataclass(frozen=True)
class RuleFiles:
    rules: Path
    """As the loader reads it: one folder per payer."""
    documents: Path

    @classmethod
    def in_folder(cls, folder: Path) -> "RuleFiles":
        return cls(folder / "rules", folder / "documents")

    def copy_to(self, folder: Path) -> "RuleFiles":
        """Replaces whatever an interrupted run may have left in the folder."""
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(self.rules, folder / "rules")
        shutil.copytree(self.documents, folder / "documents")
        return RuleFiles.in_folder(folder)

    def add_version(self, rule_set: RuleSet, document: SourceDocument) -> None:
        """The new rule set becomes the active one: the latest, with no older version pinned."""
        folder = self.rules / rule_set.payer_id
        (folder / f"v{rule_set.version}.yaml").write_text(rules_yaml(rule_set.rules), encoding="utf-8")
        payer = _read(folder / "payer.yaml")
        payer["documents"].append({"id": document.document_id, "kind": str(document.kind), "title": document.title})
        payer["priority"] = [str(code) for code in rule_set.priority]
        payer.pop("active_version", None)
        _write(folder / "payer.yaml", payer)
        path = self.documents / f"{document.document_id}.md"
        path.write_text(document.text, encoding="utf-8", newline="")

    def go_back(self, payer_id: str, version: int) -> None:
        """Removes the payer's later versions, and the documents only they cite."""
        folder = self.rules / payer_id
        kept: set[str] = set()
        removed: set[str] = set()
        for path in folder.glob("v*.yaml"):
            later = int(path.stem.removeprefix("v")) > version
            sources = [rule["source"] for rule in _read(path)["rules"]]
            (removed if later else kept).update(s["document_id"] for s in sources if "document_id" in s)
            if later:
                path.unlink()
        payer = _read(folder / "payer.yaml")
        payer["documents"] = [d for d in payer["documents"] if d["id"] not in removed - kept]
        payer.pop("active_version", None)
        _write(folder / "payer.yaml", payer)
        for document_id in removed - kept:
            (self.documents / f"{document_id}.md").unlink()


def _read(path: Path) -> dict[str, Any]:
    content: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return content


def rules_yaml(rules: list[Rule]) -> str:
    return _yaml({"rules": [r.model_dump(mode="json", exclude_none=True) for r in rules]})


def _write(path: Path, content: dict[str, Any]) -> None:
    path.write_text(_yaml(content), encoding="utf-8")


def _yaml(content: dict[str, Any]) -> str:
    return yaml.safe_dump(content, sort_keys=False, allow_unicode=True)
