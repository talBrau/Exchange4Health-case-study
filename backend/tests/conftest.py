from pathlib import Path

import pytest

from claimcheck.ingestion import PayerDirectory

BACKEND = Path(__file__).parent.parent
DATA = BACKEND.parent / "data"


@pytest.fixture
def payers() -> PayerDirectory:
    return PayerDirectory.from_file(BACKEND / "config" / "payers.yaml")
