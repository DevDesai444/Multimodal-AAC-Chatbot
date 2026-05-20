"""Project-level pytest config.

Adds:
  --smoke-offline   : skip tests marked `network` (LLM-backed assertions).

Markers registered:
  network : test requires GROQ_API_KEY for live Groq calls.
  slow    : test takes > 5 s (e.g. cross-encoder cold load on a fresh machine).

The collection hook also auto-skips `network`-marked tests when no
GROQ_API_KEY env var is set, so the offline smoke run does not need to opt in
explicitly. Passing --smoke-offline forces the same skip behaviour even when a
key is present (useful for CI runs that do not want to spend Groq tokens).
"""
import os

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--smoke-offline",
        action="store_true",
        default=False,
        help="Skip tests marked `network` (no Groq API key required).",
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "network: requires GROQ_API_KEY for live LLM calls")
    config.addinivalue_line("markers", "slow: takes > 5s (cross-encoder cold load)")


def pytest_collection_modifyitems(config, items):
    offline = config.getoption("--smoke-offline") or not os.environ.get("GROQ_API_KEY")
    if offline:
        skip = pytest.mark.skip(
            reason="--smoke-offline / no GROQ_API_KEY: skipping LLM-backed test"
        )
        for item in items:
            if "network" in item.keywords:
                item.add_marker(skip)
