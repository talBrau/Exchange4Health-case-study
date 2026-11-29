"""Payer ids, names and the aliases claim files use for them, from a config file."""

from pathlib import Path

import yaml
from pydantic import BaseModel

from claimcheck.domain import Payer


class PayerEntry(BaseModel):
    name: str
    aliases: list[str] = []


class PayerDirectory:
    def __init__(self, config: dict[str, PayerEntry]) -> None:
        self.payers = [Payer(payer_id=payer_id, name=entry.name) for payer_id, entry in config.items()]
        self._ids: dict[str, str] = {}
        for payer_id, entry in config.items():
            for alias in [payer_id, *entry.aliases]:
                if self._ids.get(_key(alias), payer_id) != payer_id:
                    raise ValueError(f"alias {alias!r} names two payers")
                self._ids[_key(alias)] = payer_id

    @classmethod
    def from_file(cls, path: Path) -> "PayerDirectory":
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls({payer_id: PayerEntry.model_validate(entry) for payer_id, entry in raw.items()})

    def resolve(self, name: str) -> str:
        """The payer id for a name in a file. Unknown names raise, never guessed."""
        try:
            return self._ids[_key(name)]
        except KeyError:
            raise ValueError(f"payer: unknown {name!r}") from None


def _key(name: str) -> str:
    return name.strip().upper()
