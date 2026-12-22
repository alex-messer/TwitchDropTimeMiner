"""The miner has to work without any GUI toolkit being available."""
from __future__ import annotations

import sys
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUI_MODULES = {"gui"}
# these only run on Windows, or build the packages
PLATFORM_MODULES = {"registry"}
MODULES = sorted(
    path.stem for path in ROOT.glob("*.py") if path.stem not in GUI_MODULES | PLATFORM_MODULES
)


@pytest.mark.parametrize("module", MODULES)
def test_module_does_not_import_tkinter(module):
    code = f"import sys, {module}; sys.exit('tkinter' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr or f"{module} imports tkinter"
