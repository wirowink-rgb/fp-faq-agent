"""
classifier.py

Two-step routing:
  1. Check hard-coded escalation trigger words first (fast, no API call).
  2. If no trigger, use Claude Haiku to classify into FAQ / COACHING / HELPJUICE / UNCLEAR.

Categories
----------
FAQ        - Has a definitive process answer that never changes
COACHING   - Needs judgment about a specific deal or client situation
HELPJUICE  - Answer exists in documentation but varies by situation
ESCALATION - Crisis / specific order / high-stakes exception → route to Wiro
UNCLEAR    - Too vague to classify → ask a clarifying question
"""

import os
import json
import anthropic

# Load escalation triggers from knowledge base
_KB_PATH = os.path.join(os.path.dirname(__file__), "data", "knowledge_base.json")
with open(_KB_PATH) as f:
    _KB = json.load(f)

ESCALATION_TRIGGERS: list[str] = [t.lower() for t in _KB.get("escalation_triggers", [])]

_client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

_CLASSIFIER_PROMPT = """\
You are a message router for a sales support bot used by campus clothing sales reps (CMs).

Classify the incoming message into EXACTLY one of these categories:

FAQ        - Has a definitive process answer that is always the same
             Examples: order minimums, how to extend a group order link, GPM thresholds,
             reimbursement process, rush proof, invoice questions, sample ordering,
             turnaround times, discount rules, philanthropy setup

COACHING   - Needs judgment or context about a specific deal/client situation
             Examples: "how do I respond to this client", "what should I say to close",
             "they want a lower price", "how do I move this forward", deal strategy questions

HELPJUICE  - Answer exists in documentation but varies by product or situation
             Examples: specific garment availability, licensing for a specific org,
             product-specific timelines, print type recommendations for a specific item

ESCALATION - Involves a specific order number, a crisis, large account exception,
             licensing dispute, or something that genuinely needs the BDM directly

UNCLEAR    - Message is too vague to classify without more information

Recent conversation history:
{history}

New message from CM: "{message}"

Reply with ONLY the category label. No explanation. One word."""


def _check_escalation_triggers(message: str) -> bool:
    """Fast keyword check before making an API call."""
    msg_lower = message.lower()
    return any(trigger in msg_lower for trigger in ESCALATION_TRIGGERS)


def classify(message: str, history: list) -> str:
    """
    Returns one of: FAQ, COACHING, HELPJUICE, ESCALATION, UNCLEAR

    history: list of {"role": "cm"|"assistant", "content": str}
    """
    # 1. Fast trigger check — no API call needed
    if _check_escalation_triggers(message):
        return "ESCALATION"

    # 2. Claude Haiku for nuanced classification
    history_text = "\n".join(
        f"{m['role'].upper()}: {m['content']}"
        for m in history[-4:]  # Only last 4 turns for classifier context
    ) if history else "None"

    try:
        response = _client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=10,
            messages=[{
                "role": "user",
                "content": _CLASSIFIER_PROMPT.format(
                    history=history_text,
                    message=message
                )
            }]
        )
        result = response.content[0].text.strip().upper()
        if result in ("FAQ", "COACHING", "HELPJUICE", "ESCALATION", "UNCLEAR"):
            return result
        return "UNCLEAR"

    except Exception as e:
        print(f"[classifier] Error: {e}")
        return "UNCLEAR"  # Fail safe — never crash on classification
