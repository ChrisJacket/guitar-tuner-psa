"""
main.py
=======
Application entry point for the Python Guitar Tuner.
"""
from venv_bootstrap import ensure_venv

if __name__ == "__main__":
    ensure_venv()
    from guitar_tuner.app import run
    run()
