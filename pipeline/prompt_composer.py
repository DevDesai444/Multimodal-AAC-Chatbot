"""Augmented prompt composer for the Phase 1 generation stage.

Layout (preserved verbatim from Milestone 2):

    SYSTEM: You are an AAC assistant for {name}, {age}, {condition}.
    Style: {communication_style}.
    Speak as {name} in first person.
    {cue_constraint}

    USER:
    ## Retrieved evidence:
    1. {doc_1}
    2. {doc_2}
    3. {doc_3}
    ## Conversation context:
    [last 4 turns]
    ## Partner says: {query}
    Respond as {name}.

When `no_evidence=True`, the "## Retrieved evidence:" section is replaced with:

    ## Retrieved evidence:
    None — answer from general knowledge only and acknowledge the absence of personal context.

When `conversation_history` is empty, the "## Conversation context:" section is "(no prior turns)".
"""
from typing import Iterable
from pipeline.config import CONV_WINDOW
from pipeline.types import EvidenceItem


def format_evidence(evidence: list[EvidenceItem], *, no_evidence: bool) -> str:
    if no_evidence or not evidence:
        return (
            "## Retrieved evidence:\n"
            "None. The personal memory store has NO entries relevant to this question.\n"
            "\n"
            "STRICT RULES for this turn:\n"
            "- Do NOT invent personal specifics: dates, appointment schedules, "
            "medication names, dosages, doctor names, family member names, pet names, "
            "place names, employer, hobbies, or any biographical detail not present in "
            "the system prompt.\n"
            "- If the partner asked a personal question (about your schedule, health, "
            "family, preferences, plans), say plainly that you don't have that on hand "
            "or haven't mentioned it. Phrasings like \"I don't have that on me right now\", "
            "\"I'd have to check\", \"I don't think I've shared that\" are all fine.\n"
            "- If the partner asked a general factual question (what is X, define Y), "
            "answer briefly from world knowledge in first person, without claiming any "
            "personal connection to it.\n"
            "- Use ONLY the name in the system prompt. Do not introduce yourself with a "
            "different name."
        )
    lines = ["## Retrieved evidence:"]
    for i, e in enumerate(evidence[:3], start=1):
        lines.append(f"{i}. {e['text']}")
    return "\n".join(lines)


def format_history(history: list[dict] | None, *, window: int = CONV_WINDOW) -> str:
    """history items: {'role': 'partner' | 'user', 'text': str}. Trim to last `window` turns."""
    if not history:
        return "## Conversation context:\n(no prior turns)"
    last = history[-window:]
    lines = ["## Conversation context:"]
    for turn in last:
        role = turn.get("role", "partner")
        text = turn.get("text", "")
        lines.append(f"- {role}: {text}")
    return "\n".join(lines)


def compose_prompt(
    *,
    profile: dict,
    cue_constraint: str,
    evidence: list[EvidenceItem],
    conversation_history: list[dict] | None,
    partner_query: str,
    no_evidence: bool,
) -> tuple[str, str]:
    name = profile.get("name", "the user")
    age = profile.get("age", "")
    condition = profile.get("condition", "")
    style = profile.get("communication_style", "natural and concise")

    system_msg = (
        f"You are an AAC assistant for {name}, {age}, {condition}.\n"
        f"Style: {style}.\n"
        f"Speak as {name} in first person.\n"
        f"{cue_constraint}"
    )

    user_msg = (
        f"{format_evidence(evidence, no_evidence=no_evidence)}\n"
        f"{format_history(conversation_history)}\n"
        f"## Partner says: {partner_query}\n"
        f"Respond as {name}."
    )

    return system_msg, user_msg
