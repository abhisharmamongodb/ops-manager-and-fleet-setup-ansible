#!/usr/bin/env python3
import os
import sys
from pathlib import Path


canonical_script = Path(__file__).resolve().parent / "hosts/render-automation-agent-inventory.py"
os.execv(canonical_script, [str(canonical_script), *sys.argv[1:]])
