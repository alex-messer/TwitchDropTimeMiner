import sys
from pathlib import Path

# constants.py derives the app folder from sys.argv[0]; under pytest that points at
# site-packages, which breaks translate.py's language file writes. Point it at main.py.
sys.argv[0] = str(Path(__file__).resolve().parent.parent / "main.py")
