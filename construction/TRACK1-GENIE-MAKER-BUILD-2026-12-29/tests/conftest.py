import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPL = ROOT / "IMPLEMENTATION"
if str(IMPL) not in sys.path:
    sys.path.insert(0, str(IMPL))

