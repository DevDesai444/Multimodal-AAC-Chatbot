"""Per-cue merge regression test for pipeline.cue_resolver (Plan 02-03).

Validates D-15 (DEFAULT_CUE_CALIBRATION constant), D-16 (strict per-cue
merge against folder profile), D-17 (profile.json fully optional + forgiving),
D-18 (one-expression resolver). Does not touch Groq / cv2 / mediapipe /
chromadb -- synthetic dict inputs + one fixture-file load only.

REQ-ID: CUE-04 (consumer-side cue → constraint mapping).

Note on fixture path: Plan 02-02 (sibling wave-1 plan) migrates the legacy
flat fixture `data/profile_aac_user_01.json` into the per-folder layout
`data/aac_user_01/profile.json`. This test reads whichever exists (per-folder
preferred) so the test is robust to wave-ordering between parallel agents.
The `cue_calibration` shape is identical in both layouts -- the migration is
a file-move, not a content edit.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.config import CUE_LABELS
from pipeline.cue_resolver import (
    DEFAULT_CUE_CALIBRATION,
    NO_CONSTRAINT,
    resolve_cue,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_fixture_profile(slug: str) -> dict:
    """Load aac_user_0X profile from per-folder layout if present, else legacy flat path.

    Plan 02-02 migrates `data/profile_<slug>.json` -> `data/<slug>/profile.json`.
    Either path is valid; the cue_calibration content is identical.
    """
    per_folder = DATA_DIR / slug / "profile.json"
    legacy = DATA_DIR / f"profile_{slug}.json"
    if per_folder.exists():
        return json.loads(per_folder.read_text())
    if legacy.exists():
        return json.loads(legacy.read_text())
    pytest.skip(f"Neither {per_folder} nor {legacy} exists -- fixture missing.")


# ----------------------------------------------------------------
# D-15: DEFAULT_CUE_CALIBRATION constant
# ----------------------------------------------------------------

def test_d15_default_constant_keys_subset_of_cue_labels():
    """D-15: DEFAULT_CUE_CALIBRATION's keys must all be valid cue labels."""
    assert set(DEFAULT_CUE_CALIBRATION.keys()).issubset(set(CUE_LABELS))


def test_d15_default_constant_canonical_values():
    """D-15: exact default-string mapping per CONTEXT.md table."""
    assert DEFAULT_CUE_CALIBRATION == {
        "thumbs_up":    "affirmative — confirm and continue",
        "thumbs_down":  "strong disagreement — push back firmly but stay respectful",
        "head_shake":   "negative — disagree gently",
        "head_nod_neg": "negative — acknowledge and pivot",
        "smile":        "positive — warm tone",
        "neutral":      "no constraint",
    }


# ----------------------------------------------------------------
# D-17: empty / partial profile fall through to defaults
# ----------------------------------------------------------------

@pytest.mark.parametrize("cue,expected", list(DEFAULT_CUE_CALIBRATION.items()))
def test_d17_empty_profile_falls_back_to_defaults(cue, expected):
    """D-17: profile.json fully optional -- resolve_cue({}, cue) returns the default."""
    assert resolve_cue({}, cue) == expected


@pytest.mark.parametrize("cue,expected", list(DEFAULT_CUE_CALIBRATION.items()))
def test_d17_profile_without_cue_calibration_key_falls_back(cue, expected):
    """D-17: profile.json with no cue_calibration key still falls back to defaults."""
    assert resolve_cue({"display_name": "Whoever"}, cue) == expected


# ----------------------------------------------------------------
# D-16: per-cue merge against partial folder profile
# ----------------------------------------------------------------

def test_d16_partial_profile_per_cue_merge_supplied_cue_wins():
    """D-16: folder-supplied value wins for the cue it explicitly sets."""
    profile = {"cue_calibration": {"thumbs_up": "FOLDER-OVERRIDE"}}
    assert resolve_cue(profile, "thumbs_up") == "FOLDER-OVERRIDE"


def test_d16_partial_profile_per_cue_merge_other_cues_use_default():
    """D-16: a partial profile (only thumbs_up set) does NOT collapse other cues to anything;
    each remaining cue independently falls back to DEFAULT_CUE_CALIBRATION."""
    profile = {"cue_calibration": {"thumbs_up": "FOLDER-OVERRIDE"}}
    assert resolve_cue(profile, "smile") == DEFAULT_CUE_CALIBRATION["smile"]
    assert resolve_cue(profile, "head_shake") == DEFAULT_CUE_CALIBRATION["head_shake"]
    assert resolve_cue(profile, "head_nod_neg") == DEFAULT_CUE_CALIBRATION["head_nod_neg"]
    assert resolve_cue(profile, "neutral") == DEFAULT_CUE_CALIBRATION["neutral"]


# ----------------------------------------------------------------
# Unknown cue + falsy cue branches
# ----------------------------------------------------------------

def test_unknown_cue_label_returns_no_constraint():
    """Cue labels outside CUE_LABELS hit the final fallback."""
    assert resolve_cue({}, "lightning_bolt") == NO_CONSTRAINT
    assert resolve_cue(
        {"cue_calibration": {"thumbs_up": "X"}}, "lightning_bolt"
    ) == NO_CONSTRAINT


def test_falsy_cue_event_returns_no_constraint():
    """cue_event=None and cue_event='' both short-circuit to NO_CONSTRAINT."""
    assert resolve_cue({}, None) == NO_CONSTRAINT
    assert resolve_cue({}, "") == NO_CONSTRAINT


# ----------------------------------------------------------------
# Fixture-profile parity: existing eval profiles unaffected by the change
# ----------------------------------------------------------------

def test_fixture_profile_parity_alex_thumbs_up_unchanged():
    """Plan 02-02 fixture profile keeps its explicit value -- eval delta-vs-baseline reproduces.

    The fixture's thumbs_up entry is 'affirmative - boost positive tone'
    (with hyphen + 'boost positive tone'), distinct from the new default
    'affirmative — confirm and continue' (with em-dash + 'confirm and
    continue'). The fixture value MUST win.
    """
    profile = _load_fixture_profile("aac_user_01")
    assert resolve_cue(profile, "thumbs_up") == "affirmative - boost positive tone"


def test_fixture_profile_parity_all_5_cues_use_fixture_values():
    """For each of the 5 cues, the fixture profile value (NOT the default) is returned."""
    profile = _load_fixture_profile("aac_user_01")
    for cue in CUE_LABELS:
        expected_from_fixture = profile["cue_calibration"][cue]
        assert resolve_cue(profile, cue) == expected_from_fixture


# ----------------------------------------------------------------
# Backward-compat alias for the old DEFAULT_CONSTRAINT name
# ----------------------------------------------------------------

def test_backward_compat_default_constraint_alias():
    """DEFAULT_CONSTRAINT is preserved as an alias for NO_CONSTRAINT (legacy import paths)."""
    from pipeline.cue_resolver import DEFAULT_CONSTRAINT
    assert DEFAULT_CONSTRAINT == NO_CONSTRAINT
