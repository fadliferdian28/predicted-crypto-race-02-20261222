"""Sandbox entrypoint for predicted-crypto-race-02 (stdlib only, offline).

The make.fun grader sandbox has no network and no secrets; its whole job is
to hand over the bind receipt. Copy PREDICTED.json from the repository root
(MAKEFUN_BOT_DIR, default /bot) to MAKEFUN_OUTPUT_DIR/PREDICTED.json
(default /output), writing directly to the final path.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def main() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    src = bot_dir / "PREDICTED.json"
    if not src.is_file():
        print(f"PREDICTED.json missing in {bot_dir}", file=sys.stderr)
        return 1
    shutil.copyfile(src, output_dir / "PREDICTED.json")
    size = (output_dir / "PREDICTED.json").stat().st_size
    print(f"PREDICTED.json copied to output ({size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
