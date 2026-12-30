"""Select one data tree for the entire server or management process."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OFFLINE = (ROOT / "OFFLINE_ONLY").is_file() or "--offline" in sys.argv
DATA = ROOT / ("offline-data" if OFFLINE else "data")

AUTO_UPDATE = DATA / "auto-update.enabled"


def weather_access():
    """Intranet downloads require an explicit choice on this installation."""
    return not OFFLINE or AUTO_UPDATE.is_file()
