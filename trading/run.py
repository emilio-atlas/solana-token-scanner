"""
Run the Trading API from any working directory.

Adds the repo root to sys.path and PYTHONPATH so `trading` is found
(even in uvicorn's reload subprocess). Use from inside trading/:  python run.py
Or from repo root:  uvicorn trading.api.main:app --port 8001 --reload
"""

import os
import sys
from pathlib import Path

# trading/run.py -> trading/ -> repo root
_repo_root = Path(__file__).resolve().parent.parent
_repo_root_str = str(_repo_root)
if _repo_root_str not in sys.path:
    sys.path.insert(0, _repo_root_str)
# So uvicorn reload subprocess finds trading too
prev = os.environ.get("PYTHONPATH", "")
os.environ["PYTHONPATH"] = _repo_root_str + (os.pathsep + prev if prev else "")

if __name__ == "__main__":
    import uvicorn
    from trading.core.config import get_trading_settings
    settings = get_trading_settings()
    uvicorn.run(
        "trading.api.main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )
