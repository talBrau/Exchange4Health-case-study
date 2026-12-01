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

from claimcheck.domain import DocumentKind, RuleSet, SourceDocument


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
        rules = [r.model_dump(mode="json", exclude_none=True) for r in rule_set.rules]
        _write(folder / f"v{rule_set.version}.yaml", {"rules": rules})
        payer = _read(folder / "payer.yaml")
        payer["documents"].append({"id": document.document_id, "kind": str(document.kind), "title": document.title})
        payer["priority"] = [str(code) for code in rule_set.priority]
        payer.pop("active_version", None)
        _write(folder / "payer.yaml", payer)
        path = self.documents / f"{document.document_id}.md"
        path.write_text(document.text, encoding="utf-8", newline="")

    def without_bulletins(self) -> None:
        """Every payer back to before the first version that cites a bulletin. A rule learned from denials stays."""
        for path in self.rules.glob("*/payer.yaml"):
            bulletins = {d["id"] for d in _read(path)["documents"] if d["kind"] == DocumentKind.BULLETIN}
            versions = {int(p.stem.removeprefix("v")): _read(p)["rules"] for p in path.parent.glob("v*.yaml")}
            citing = [n for n, rules in versions.items() if any(_cited(r) in bulletins for r in rules)]
            if citing:
                self.go_back(path.parent.name, min(citing) - 1)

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


def _cited(rule: dict[str, Any]) -> str | None:
    cited: str | None = rule["source"].get("document_id")
    return cited


def _read(path: Path) -> dict[str, Any]:
    content: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return content


def _write(path: Path, content: dict[str, Any]) -> None:
    path.write_text(yaml.safe_dump(content, sort_keys=False, allow_unicode=True), encoding="utf-8")
