"""`uv run api --demo`: the app as it was before any payer's bulletin.

Own database and own copy of the rules, so nothing else is touched. Restarting continues where it was.
"""

import shutil
from pathlib import Path

from claimcheck import cli
from claimcheck.rules import RuleFiles

DB = Path("demo.db")


def start_demo(reset: bool, committed: RuleFiles, data: Path) -> Path:
    """The demo's database, made first if it does not exist or on `reset`."""
    work_dir = DB.with_suffix(".rules")
    if reset or not DB.exists():
        DB.unlink(missing_ok=True)
        shutil.rmtree(work_dir, ignore_errors=True)
        committed.copy_to(work_dir / "0").without_bulletins()
        # Last, so that an interrupted start is made again.
        cli.main(["--data", str(data), "--db", str(DB)])
    return DB
