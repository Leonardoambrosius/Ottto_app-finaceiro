import sys
from datetime import date
from pathlib import Path

import pytest

# permite `import otto_ia` e `import dados` rodando de nucleo/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

HOJE = date(2026, 11, 27)  # sexta


@pytest.fixture
def hoje() -> date:
    return HOJE
