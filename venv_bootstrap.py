"""Runs the app inside .venv with requirements.txt installed (set GUITAR_TUNER_NO_VENV=1 to skip)."""
import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
STAMP = VENV_DIR / ".requirements.sha256"


def ensure_venv() -> None:
    if getattr(sys, "frozen", False) or os.environ.get("GUITAR_TUNER_NO_VENV") == "1":
        return

    try:
        in_venv = Path(sys.prefix).resolve() == VENV_DIR.resolve()
    except OSError:
        in_venv = False

    if in_venv:
        if REQUIREMENTS.exists():
            wanted = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
            if not (STAMP.exists() and STAMP.read_text(encoding="utf-8").strip() == wanted):
                print("Installing packages from requirements.txt into .venv ...", flush=True)
                subprocess.check_call([sys.executable, "-m", "pip", "install",
                                       "--disable-pip-version-check", "-r", str(REQUIREMENTS)])
                STAMP.write_text(wanted, encoding="utf-8")
        return

    python = VENV_DIR / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        print(f"Creating virtual environment in {VENV_DIR} ...", flush=True)
        venv.EnvBuilder(with_pip=True, clear=VENV_DIR.exists()).create(VENV_DIR)

    argv = list(sys.argv)
    if argv:
        script = Path(argv[0].strip().strip("\"'"))
        argv[0] = str(script if script.is_absolute() else (Path.cwd() / script).resolve())
    sys.exit(subprocess.call([str(python), *argv]))
