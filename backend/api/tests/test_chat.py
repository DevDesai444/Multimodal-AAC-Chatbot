"""Chat route tests.

We monkeypatch pipeline.orchestrator.respond / accept_feedback /
reset_priors so the route exercises end-to-end (request -> Pydantic
validation -> JSON response) without touching Groq or chroma_db.
"""
from __future__ import annotations

from backend.api.routes import chat as chat_route


_FAKE_RESULT = {
    "candidates": ["yes ok", "sure thing", "alright"],
    "intent_class": "personal",
    "intent_confidence": 0.91,
    "intent_fallback_used": False,
    "evidence": [
        {"bucket": "family", "text": "uncle visited", "score": 0.73},
    ],
    "cue_constraint": "joy - amplify warmth in response",
    "no_evidence": False,
    "latency_ms": {
        "router": 12,
        "retrieve": 34,
        "rerank": 56,
        "generate": 780,
        "total": 882,
    },
    "tokens": {"prompt": 421, "completion": 38},
    "fallback": False,
    "fallback_model": None,
    "conflict_detected": False,
}


def test_respond_returns_canned_result(client, monkeypatch):
    def fake_respond(**kwargs):
        # capture is irrelevant; just assert the call site passes through.
        return dict(_FAKE_RESULT)

    monkeypatch.setattr(chat_route.orchestrator, "respond", fake_respond)

    r = client.post(
        "/api/chat/respond",
        json={
            "persona_id": "aac_user_01",
            "partner_utterance": "How was your day?",
            "cue_event": "smile",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["candidates"] == _FAKE_RESULT["candidates"]
    assert body["intent_class"] == "personal"
    assert body["latency_ms"]["total"] == 882
    assert body["tokens"]["completion"] == 38


def test_accept_bumps_prior_and_skips_pair_when_no_text(client, monkeypatch):
    monkeypatch.setattr(
        chat_route.orchestrator, "accept_feedback", lambda slug, bucket: 1.42,
    )

    r = client.post(
        "/api/chat/accept",
        json={"folder_slug": "aac_user_01", "bucket": "family"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["new_prior"] == 1.42
    assert body["session_pair_appended"] is False


def test_accept_with_query_and_response_appends_session_pair(client, monkeypatch):
    monkeypatch.setattr(
        chat_route.orchestrator, "accept_feedback", lambda slug, bucket: 1.42,
    )
    calls = []

    def fake_embed(s: str):
        calls.append(s)
        # deps.SESSION_PREFERRED stores opaque objects; any sentinel works.
        return f"emb({s})"

    monkeypatch.setattr(chat_route.reranker, "_embed_text", fake_embed)

    r = client.post(
        "/api/chat/accept",
        json={
            "folder_slug": "aac_user_01",
            "bucket": "family",
            "query": "How was your day?",
            "response_text": "good thanks",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["session_pair_appended"] is True
    # Two embed calls: one for query, one for response.
    assert calls == ["How was your day?", "good thanks"]


def test_reset_clears_priors_and_session(client, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        chat_route.orchestrator,
        "reset_priors",
        lambda slug: captured.setdefault("slug", slug),
    )
    r = client.post("/api/chat/reset/aac_user_01")
    assert r.status_code == 200, r.text
    assert r.json() == {"reset": True}
    assert captured == {"slug": "aac_user_01"}
