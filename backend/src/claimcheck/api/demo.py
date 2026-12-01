"""`uv run api --demo PAYER VERSION`: the app as it was before the payer's later bulletins.

Own database and own copy of the rules, so nothing else is touched. Restarting continues where it was.
"""

import shutil
import sys
from pathlib import Path

from claimcheck import cli
from claimcheck.rules import RuleFiles


def start_demo(payer_id: str, version: str, reset: bool, committed: RuleFiles, data: Path) -> Path:
    """The demo's database, made first if it does not exist or on `reset`."""
    # Only names that exist, so that neither can be any other path.
    if f"{payer_id}/v{version}" not in {f"{p.parent.name}/{p.stem}" for p in committed.rules.glob("*/v*.yaml")}:
        sys.exit(f"{committed.rules} has no payer {payer_id} with version {version}.")
    db = Path(f"demo-{payer_id}-v{version}.db")
    work_dir = db.with_suffix(".rules")
    if reset or not db.exists():
        db.unlink(missing_ok=True)
        shutil.rmtree(work_dir, ignore_errors=True)
        committed.copy_to(work_dir / "0").go_back(payer_id, int(version))
        # Last, so that an interrupted start is made again.
        cli.main(["--data", str(data), "--db", str(db)])
    return db
