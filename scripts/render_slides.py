#!/usr/bin/env python3
"""Render outputs/slides.pptx — the 10-slide deck for the May 6 in-class demo.

Deterministic pure-Python generator built on `python-pptx`. Closes DOC-04
(Plan 05-04). The deck mirrors the CONTEXT.md outline:

    1.  Title                      — Multimodal AAC Chatbot
    2.  Problem                    — AAC, training-free, 6 s budget
    3.  System architecture        — embeds paper/figures/architecture_diagram.png
    4.  Agentic pipeline           — 3-class intent → 5-bucket retrieval
    5.  Multimodal cue layer       — MediaPipe Hands + Face + Iris
    6.  BONUS features             — BON-01..04 one-liners
    7.  Baseline vs Phase 3        — embeds paper/figures/baseline_vs_phase3.png
    8.  Ablations                  — embeds paper/figures/ablation_p3.png
    9.  Limitations + Future Work  — text only
    10. Live Demo                  — text only + backup-video footer

Lazy-import discipline (CONTEXT.md cross-cutting): `python-pptx` is imported
INSIDE ``main()``, not at module top, so ``import scripts.render_slides``
(or an importlib-driven module load) does not pull pptx into ``sys.modules``.

Usage::

    python scripts/render_slides.py
    python scripts/render_slides.py --results outputs/phase3_results.json
    python scripts/render_slides.py --out /tmp/custom.pptx
    python scripts/render_slides.py --diagram some/other/diagram.png

Exit codes:
    0  success — outputs/slides.pptx written.
    1  python-pptx is not installed (clean ImportError, NOT a traceback).

Idempotency: re-running overwrites the .pptx atomically; safe to call
during a dry-run loop.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Module-top constants (no pptx import here — lazy-import discipline)
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent

# M2 baseline anchor — carried forward from STATE.md.
# Used as the LEFT column of the slide-7 results table when phase3_results.json
# is missing or has zero-filled values.
M2_BASELINE = {
    "intent_accuracy": 0.733,
    "P_at_3": 0.289,
    "bucket_hit_rate": 0.700,
    "faithfulness": 0.441,
    "p95_latency_ms": 3676.0,
}

# Default paths (overridable via CLI).
DEFAULT_RESULTS_PATH = REPO_ROOT / "outputs" / "phase3_results.json"
DEFAULT_ABLATIONS_PATH = REPO_ROOT / "outputs" / "ablations.json"
DEFAULT_OUT_PATH = REPO_ROOT / "outputs" / "slides.pptx"
DEFAULT_DIAGRAM_PATH = REPO_ROOT / "paper" / "figures" / "architecture_diagram.png"
DEFAULT_BASELINE_FIG_PATH = REPO_ROOT / "paper" / "figures" / "baseline_vs_phase3.png"
DEFAULT_ABLATION_FIG_PATH = REPO_ROOT / "paper" / "figures" / "ablation_p3.png"

# Slide outline locked to the CONTEXT.md decision block. Each entry is a
# (title, [bullets], optional_image_path) triple. None for image_path means
# text-only. The image path is resolved relative to REPO_ROOT.
# Numeric placeholders ("XX.X%") are replaced at runtime when
# outputs/phase3_results.json carries non-zero values; otherwise the
# placeholder ships and Plan 05-05 swaps it in the May 5 dry-run pass.
SLIDE_OUTLINE: list[dict[str, Any]] = [
    {  # 1
        "title": "Multimodal AAC Chatbot",
        "bullets": [
            "Project 4 — Multimodal AAC Chatbot",
            "Dev Desai",
            "CSE 635 NLP and Text Mining (Spring 2026)",
        ],
        "image": None,
        "kind": "title",
    },
    {  # 2
        "title": "AAC, Training-Free, 6 s Budget",
        "bullets": [
            "AAC users need their own voice — not a generic LLM voice.",
            "No fine-tuning — identity comes from runtime evidence injection.",
            "End-to-end response budget is 6 seconds (course spec).",
        ],
        "image": None,
        "kind": "text",
    },
    {  # 3
        "title": "7-Stage Agentic Pipeline",
        "bullets": [],
        "image": "diagram",  # resolved at render-time to args.diagram
        "kind": "image",
    },
    {  # 4
        "title": "3-Class Intent → 5-Bucket Retrieval",
        "bullets": [
            "LLM CoT intent router (Groq llama-3.1) — {intent_baseline} → {intent_phase3}.",
            "Dense MiniLM embeddings + ChromaDB; 5 buckets per user folder.",
            "Cross-encoder rerank (ms-marco-MiniLM) selects the top 3.",
        ],
        "image": None,
        "kind": "text",
    },
    {  # 5
        "title": "MediaPipe Hands + Face + Iris",
        "bullets": [
            "Hand: thumbs_up / thumbs_down / open.",
            "Face: smile / head-shake / head-nod / neutral.",
            "Iris: gaze trigger drives BON-03 retrieval boost.",
        ],
        "image": None,
        "kind": "text",
    },
    {  # 6
        "title": "Four BONUS Features Layered Additively",
        "bullets": [
            "BON-01: latency fallback (tier-2 model when primary > 6 s).",
            "BON-02: candidate-selection feedback (rerank boost from accept history).",
            "BON-03: gaze-based retrieval (1.5 s gaze on Family region → π_b ← 2.0).",
            "BON-04: conflict resolution (head_shake + 'I said yes' → 'Did you mean…?').",
        ],
        "image": None,
        "kind": "text",
    },
    {  # 7
        "title": "Baseline vs Phase 3 (60-query eval)",
        "bullets": [],  # filled by _build_results_bullets at render-time
        "image": "baseline_fig",  # resolved at render-time
        "kind": "results",
    },
    {  # 8
        "title": "Ablation Matrix",
        "bullets": [
            "A1: TF-IDF anchor (M2) vs LLM CoT (Phase 3) — intent accuracy.",
            "A2-P3: rerank ON vs OFF — P@3.",
            "A2-FAITH: rerank ON vs OFF — faithfulness mean.",
            "A3: MiniLM vs bge-small-en-v1.5 — P@3.",
            "A4: entity-overlap (M2) vs NLI (Phase 3) — faithfulness.",
        ],
        "image": "ablation_fig",
        "kind": "image",
    },
    {  # 9
        "title": "Limitations + Future Work",
        "bullets": [
            "Synthetic data only — IRB needed for a real AAC user pilot.",
            "Bucket priors reset between sessions — long-term learning is future work.",
            "Latency depends on Groq region health — on-device tier-3 fallback is a roadmap item.",
        ],
        "image": None,
        "kind": "text",
    },
    {  # 10
        "title": "Live Demo",
        "bullets": [
            "Streamlit app, real webcam, real Groq call.",
            "Folder picker → bind Alex / Maria / Jamie fixture.",
            "Partner query → 3 candidates → click to accept → priors update.",
            "Backup: outputs/demo_video.mp4 if live fails.",
        ],
        "image": None,
        "kind": "text",
    },
]


def _load_json_safely(path: Path) -> dict[str, Any] | None:
    """Return parsed JSON dict if path exists and parses; else None.

    Never raises on a missing file. Prints a [WARN] line so the operator
    knows the slide will fall back to placeholders.
    """
    if not path.exists():
        print(f"[WARN] results JSON not found at {path}; "
              f"slide 7 will use M2-baseline → XX.X placeholders.")
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError) as exc:
        print(f"[WARN] could not parse {path}: {exc!r}; "
              f"slide 7 will use M2-baseline → XX.X placeholders.")
        return None


def _format_pct(value: float | None, fallback: str = "XX.X%") -> str:
    """Render a fraction as a one-decimal percentage string, or fallback."""
    if value is None:
        return fallback
    try:
        v = float(value)
    except (TypeError, ValueError):
        return fallback
    if v == 0.0:
        # Treat 0 as "not yet measured" — placeholder ship.
        return fallback
    return f"{v * 100:.1f}%"


def _format_ms(value: float | None, fallback: str = "X,XXX ms") -> str:
    if value is None:
        return fallback
    try:
        v = float(value)
    except (TypeError, ValueError):
        return fallback
    if v == 0.0:
        return fallback
    return f"{v:,.0f} ms"


def _format_baseline_pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _format_baseline_ms(value: float) -> str:
    return f"{value:,.0f} ms"


def _build_results_bullets(results: dict[str, Any] | None) -> list[str]:
    """Slide-7 bullet list: 5 metric pairs (M2 baseline → Phase 3).

    If the aggregate values are non-zero, render as "73.3% → 91.7%". If
    missing or zero, render as "73.3% → XX.X%" so Plan 05-05 can swap the
    measured number in once the May 5 dry-run materialises the JSON.
    """
    agg = (results or {}).get("aggregate", {}) if results else {}
    intent = _format_pct(agg.get("intent_accuracy"))
    p_at_3 = _format_pct(agg.get("P_at_3"))
    bucket = _format_pct(agg.get("bucket_hit_rate"))
    # Eval JSON uses faithfulness_mean; tolerate either key for robustness.
    faith_value = agg.get("faithfulness_mean")
    if faith_value is None:
        faith_value = agg.get("faithfulness")
    faith = _format_pct(faith_value)
    p95 = _format_ms(agg.get("p95_latency_ms"))

    return [
        f"Intent accuracy: {_format_baseline_pct(M2_BASELINE['intent_accuracy'])} → {intent}",
        f"Retrieval P@3: {_format_baseline_pct(M2_BASELINE['P_at_3'])} → {p_at_3}",
        f"Bucket hit rate: {_format_baseline_pct(M2_BASELINE['bucket_hit_rate'])} → {bucket}",
        f"Faithfulness: {_format_baseline_pct(M2_BASELINE['faithfulness'])} → {faith}",
        f"Latency P95: {_format_baseline_ms(M2_BASELINE['p95_latency_ms'])} → {p95}",
    ]


def _interpolate_bullets(bullets: list[str], context: dict[str, str]) -> list[str]:
    """Apply str.format(**context) to each bullet; tolerate missing keys."""
    out: list[str] = []
    for b in bullets:
        try:
            out.append(b.format(**context))
        except (KeyError, IndexError):
            out.append(b)
    return out


def _resolve_image(slide_image_key: str | None, args: argparse.Namespace) -> Path | None:
    """Map the slide's image key to the resolved Path, or None for text-only."""
    if slide_image_key is None:
        return None
    mapping = {
        "diagram": Path(args.diagram),
        "baseline_fig": Path(args.baseline_fig),
        "ablation_fig": Path(args.ablation_fig),
    }
    return mapping.get(slide_image_key)


# ---------------------------------------------------------------------------
# Slide assembly helpers (called from main, after pptx import)
# ---------------------------------------------------------------------------

def _add_text_slide(prs, title: str, bullets: list[str], pptx_units) -> None:
    """Add a 1-headline + N-bullet slide using the Title and Content layout."""
    Inches, Pt, RGBColor = pptx_units
    layout = prs.slide_layouts[1]  # "Title and Content"
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = title
    if not bullets:
        return
    body = slide.placeholders[1].text_frame
    body.text = bullets[0]
    for b in bullets[1:]:
        p = body.add_paragraph()
        p.text = b


def _add_title_slide(prs, title: str, bullets: list[str], pptx_units) -> None:
    """Slide 1 uses the Title layout (subtitle placeholder)."""
    Inches, Pt, RGBColor = pptx_units
    layout = prs.slide_layouts[0]  # "Title Slide"
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = title
    if len(slide.placeholders) > 1 and bullets:
        slide.placeholders[1].text = "\n".join(bullets)


def _add_image_slide(
    prs,
    title: str,
    bullets: list[str],
    image_path: Path | None,
    pptx_units,
) -> None:
    """Title + figure (architecture diagram or result plot).

    If the figure is missing, prints [WARN] and falls back to a text-only
    slide so the deck still has 10 slides.
    """
    Inches, Pt, RGBColor = pptx_units
    layout = prs.slide_layouts[5]  # "Title Only"
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = title

    if image_path is not None and image_path.exists():
        try:
            slide.shapes.add_picture(
                str(image_path),
                left=Inches(1.0),
                top=Inches(1.6),
                width=Inches(8.0),
            )
        except Exception as exc:  # broad: pptx + Pillow can raise many shapes
            print(f"[WARN] failed to embed {image_path}: {exc!r}; "
                  f"slide '{title}' will be text-only.")
    else:
        print(f"[WARN] missing image for slide '{title}' "
              f"(expected at {image_path}); slide will be text-only.")

    # If we have bullet text in addition to the figure, drop a small text
    # box below the image. (Slide 8 uses this for the 5 ablation IDs.)
    if bullets:
        from pptx.util import Inches as _In, Pt as _Pt  # local re-bind
        textbox = slide.shapes.add_textbox(
            left=_In(0.5),
            top=_In(5.5),
            width=_In(9.0),
            height=_In(2.0),
        )
        tf = textbox.text_frame
        tf.word_wrap = True
        tf.text = bullets[0]
        for b in bullets[1:]:
            p = tf.add_paragraph()
            p.text = b
        for paragraph in tf.paragraphs:
            for run in paragraph.runs:
                run.font.size = _Pt(14)


def _add_results_slide(
    prs,
    title: str,
    bullets: list[str],
    image_path: Path | None,
    pptx_units,
) -> None:
    """Slide 7: figure on the left, 5 metric bullets on the right."""
    Inches, Pt, RGBColor = pptx_units
    layout = prs.slide_layouts[5]  # "Title Only"
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = title

    if image_path is not None and image_path.exists():
        try:
            slide.shapes.add_picture(
                str(image_path),
                left=Inches(0.4),
                top=Inches(1.8),
                width=Inches(5.5),
            )
        except Exception as exc:
            print(f"[WARN] failed to embed {image_path}: {exc!r}.")
    else:
        print(f"[WARN] missing baseline-vs-phase3 figure (expected at {image_path}); "
              f"slide 7 will show metric bullets only.")

    # Metric bullets to the right of the figure.
    textbox = slide.shapes.add_textbox(
        left=Inches(6.0),
        top=Inches(1.8),
        width=Inches(3.8),
        height=Inches(5.0),
    )
    tf = textbox.text_frame
    tf.word_wrap = True
    if bullets:
        tf.text = bullets[0]
        for b in bullets[1:]:
            p = tf.add_paragraph()
            p.text = b
    for paragraph in tf.paragraphs:
        for run in paragraph.runs:
            run.font.size = Pt(14)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render outputs/slides.pptx — 10-slide deck for the May 6 demo."
    )
    parser.add_argument(
        "--results", default=str(DEFAULT_RESULTS_PATH),
        help="Path to outputs/phase3_results.json (default: %(default)s).",
    )
    parser.add_argument(
        "--ablations", default=str(DEFAULT_ABLATIONS_PATH),
        help="Path to outputs/ablations.json (default: %(default)s; reserved for future use).",
    )
    parser.add_argument(
        "--out", default=str(DEFAULT_OUT_PATH),
        help="Path to write the .pptx (default: %(default)s).",
    )
    parser.add_argument(
        "--diagram", default=str(DEFAULT_DIAGRAM_PATH),
        help="Path to architecture diagram PNG (default: %(default)s).",
    )
    parser.add_argument(
        "--baseline-fig", dest="baseline_fig", default=str(DEFAULT_BASELINE_FIG_PATH),
        help="Path to baseline_vs_phase3.png (default: %(default)s).",
    )
    parser.add_argument(
        "--ablation-fig", dest="ablation_fig", default=str(DEFAULT_ABLATION_FIG_PATH),
        help="Path to ablation_p3.png (default: %(default)s).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Render the deck. Returns 0 on success, non-zero on hard failure."""
    args = _parse_args(argv)

    # Lazy import — guarded with a clean error message (no traceback).
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt
        from pptx.dml.color import RGBColor
    except ImportError:
        print(
            "[FAIL] python-pptx is not installed.\n"
            "       Install it with: pip install 'python-pptx>=1.0,<2'\n"
            "       (or: pip install -r requirements.txt)",
            file=sys.stderr,
        )
        return 1

    pptx_units = (Inches, Pt, RGBColor)

    # Load inputs.
    results = _load_json_safely(Path(args.results))
    # ablations.json reserved for future per-row numeric fill on slide 8.
    _ = _load_json_safely(Path(args.ablations))

    # Build the slide-7 metric bullets dynamically.
    results_bullets = _build_results_bullets(results)

    # Build the slide-4 intent-baseline interpolation context.
    agg = (results or {}).get("aggregate", {}) if results else {}
    interp_context = {
        "intent_baseline": _format_baseline_pct(M2_BASELINE["intent_accuracy"]),
        "intent_phase3": _format_pct(agg.get("intent_accuracy")),
    }

    # Begin rendering.
    t0 = time.perf_counter()
    prs = Presentation()  # default 10-inch wide / 7.5-inch tall blank deck

    for idx, spec in enumerate(SLIDE_OUTLINE, start=1):
        title = spec["title"]
        bullets = _interpolate_bullets(spec["bullets"], interp_context)
        image_key = spec.get("image")
        image_path = _resolve_image(image_key, args)
        kind = spec["kind"]

        if kind == "title":
            _add_title_slide(prs, title, bullets, pptx_units)
        elif kind == "text":
            _add_text_slide(prs, title, bullets, pptx_units)
        elif kind == "image":
            _add_image_slide(prs, title, bullets, image_path, pptx_units)
        elif kind == "results":
            # Use the dynamic metric bullets for slide 7.
            _add_results_slide(prs, title, results_bullets, image_path, pptx_units)
        else:
            # Defensive: unknown kind falls back to text.
            _add_text_slide(prs, title, bullets, pptx_units)

    # Ensure parent directory exists.
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Save.
    prs.save(str(out_path))
    elapsed = time.perf_counter() - t0
    n_slides = len(prs.slides)
    print(f"[OK] saved {out_path} with {n_slides} slides in {elapsed:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
