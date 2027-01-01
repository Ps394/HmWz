"""Compatibility entry point for the registration merge utility."""

from __future__ import annotations

import runpy
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "db-merge.py"
_namespace = runpy.run_path(str(_SCRIPT), run_name="hmwz_registration_db_merge")

merge_database = _namespace["merge_database"]
main = _namespace["main"]


if __name__ == "__main__":
    main()
