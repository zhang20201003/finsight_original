#!/usr/bin/env python3
"""Backward-compatible shim for legacy tracking citation imports.

The canonical implementation lives in the API gateway service package so tests,
chat post-processing, and tracking scripts all use the same resolver.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
API_GATEWAY_DIR = REPO_ROOT / "apps" / "api-gateway"
api_gateway_path = str(API_GATEWAY_DIR)
if api_gateway_path not in sys.path:
    sys.path.insert(0, api_gateway_path)

from services.local_citations import *  # noqa: F401,F403,E402
from services.local_citations import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
