"""Optional ExifTool integration.

ExifTool is used only for metadata edits on formats this project cannot rewrite losslessly by itself
(WebP, TIFF). If it is not installed, those operations fail with a clear message; everything else works.

Safety measures:
* Arguments are passed as a list (no shell). Tag values come from validated parameters (printable ASCII).
* ``-config ""`` disables loading a user configuration file, which ExifTool would execute as Perl.
* It runs on a randomly named copy in the storage tmp area, never on a registered original.
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess
from pathlib import Path

from app.offensive.base import AttackPreconditionError

TIMEOUT_SECONDS = 30


def find_exiftool() -> str | None:
    return shutil.which("exiftool")


def run_exiftool(executable: str, data: bytes, extension: str, args: list[str], tmp_dir: Path) -> bytes:
    path = tmp_dir / f"{secrets.token_hex(16)}.{extension}"
    path.write_bytes(data)
    try:
        cmd = [executable, "-config", "", "-q", "-q", "-m", "-overwrite_original", *args, str(path)]
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_dir), "LC_ALL": "C"}
        try:
            proc = subprocess.run(
                cmd, capture_output=True, timeout=TIMEOUT_SECONDS, check=False, stdin=subprocess.DEVNULL, env=env
            )
        except subprocess.TimeoutExpired as exc:
            raise AttackPreconditionError("ExifTool did not finish within the time limit.") from exc
        if proc.returncode != 0:
            raise AttackPreconditionError("ExifTool could not modify this file's metadata.")
        return path.read_bytes()
    finally:
        path.unlink(missing_ok=True)
        # ExifTool may leave a backup if -overwrite_original fails part-way
        Path(f"{path}_original").unlink(missing_ok=True)
