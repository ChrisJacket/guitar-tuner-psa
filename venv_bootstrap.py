"""
venv_bootstrap.py
=================
Runs the application inside the project's ``.venv`` with ``requirements.txt``
installed, creating/updating it on demand. Standard library only, because it
runs before any third-party package can be imported.

Set ``GUITAR_TUNER_NO_VENV=1`` to skip the bootstrap and use the current
interpreter as-is.
"""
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
SKIP_ENV_VAR = "GUITAR_TUNER_NO_VENV"


def _venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def _running_in_project_venv() -> bool:
    try:
        return Path(sys.prefix).resolve() == VENV_DIR.resolve()
    except OSError:
        return False


def _requirements_hash() -> str:
    if not REQUIREMENTS.exists():
        return ""
    return hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()


def _install_requirements() -> None:
    """Install requirements into the active venv when requirements.txt changed."""
    wanted = _requirements_hash()
    if not wanted:
        return
    if STAMP.exists() and STAMP.read_text(encoding="utf-8").strip() == wanted:
        return
    print("Installing packages from requirements.txt into .venv ...", flush=True)
    subprocess.check_call([sys.executable, "-m", "pip", "install",
                           "--disable-pip-version-check", "-r", str(REQUIREMENTS)])
    STAMP.write_text(wanted, encoding="utf-8")


def _create_venv() -> None:
    print(f"Creating virtual environment in {VENV_DIR} ...", flush=True)
    # clear=True repairs a half-created/broken .venv that lacks an interpreter.
    venv.EnvBuilder(with_pip=True, clear=VENV_DIR.exists()).create(VENV_DIR)


def ensure_venv() -> None:
    """Make sure the current process runs in .venv with all requirements.

    If called from another interpreter, the venv is created when missing and
    the current script is re-launched with the venv's Python; this process
    then exits with the child's exit code.
    """
    if os.environ.get(SKIP_ENV_VAR) == "1":
        return
    if _running_in_project_venv():
        _install_requirements()
        return

    python = _venv_python()
    if not python.exists():
        _create_venv()
    argv = list(sys.argv)
    if argv:
        script = argv[0].strip()
        if len(script) >= 2 and script[0] == script[-1] and script[0] in "\"'":
            script = script[1:-1]
        script_path = Path(script)
        if not script_path.is_absolute():
            script_path = (Path.cwd() / script_path).resolve()
        argv[0] = str(script_path)
    result = subprocess.call([str(python), *argv])
    sys.exit(result)
