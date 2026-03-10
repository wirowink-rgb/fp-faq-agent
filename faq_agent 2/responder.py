"""
responder.py

Handles response generation for each classification category.

FAQ        → Haiku reads message + picks best KB answer (semantic match, not keywords)
COACHING   → Claude + system prompt, ask for more context
HELPJUICE  → Return direct link suggestion + search tip
ESCALATION → Fixed escalation message
UNCLEAR    → Ask a clarifying question
"""

import os
import json
import anthropic
import helpjuice

# ── Load knowledge base ────────────────────────────────────────────────────────

_KB_PATH = os.path.join(os.path.dirname(__file__), "data", "knowledge_base.json")
with open(_KB_PATH) as f:
    _KB = json.load(f)

_FAQS: list[dict] = _KB["faqs"]
_HELPJUICE_REDIRECTS: list[dict] = _KB["helpjuice_redirects"]

_client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

# ── FAQ index (built once at startup) ─────────────────────────────────────────

def _build_faq_index() -> str:
    """
    Compact index of all FAQs sent to Haiku for semantic matching.
    Each line: id | first 90 chars of the answer (enough to know what it covers).
    """
    lines = []
    for faq in _FAQS:
        desc = faq["answer"][:90].rstrip(",. ")
        lines.append(f"{faq['id']} | {desc}")
    return "\n".join(lines)

_FAQ_INDEX = _build_faq_index()

_MATCHER_PROMPT = """\
You are a FAQ matcher for a Fresh Prints campus apparel sales support agent.
A campus sales rep sent a message. Find the single best matching FAQ from the list below.

Rules:
- Return ONLY the FAQ id (e.g. "timeline_tight_deadline")
- Return NONE if no FAQ reasonably fits — don't force a match
- Match on what the CM needs to know, not just surface keywords

FAQ LIST:
{faq_index}

CM MESSAGE:
"{message}"

Reply with ONLY the FAQ id or the word NONE."""


# ── FAQ retrieval ──────────────────────────────────────────────────────────────

def _find_faq_semantic(message: str) -> dict | None:
    """
    Use Haiku to semantically pick the best FAQ.
    Reads the full message in plain English — no keyword tricks needed.
    """
    try:
        response = _client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=20,
            messages=[{
                "role": "user",
                "content": _MATCHER_PROMPT.format(
                    faq_index=_FAQ_INDEX,
                    message=message
                )
            }]
        )
        faq_id = response.content[0].text.strip().strip('"').lower()
        if faq_id == "none":
            return None
        match = next((f for f in _FAQS if f["id"] == faq_id), None)
        if match:
            print(f"[responder] Semantic match: {faq_id}")
        else:
            print(f"[responder] Haiku returned unknown id: {faq_id}")
        return match
    except Exception as e:
        print(f"[responder] Semantic match error: {e}")
        return None


def _keyword_score(message: str, keywords: list[str]) -> float:
    """Keyword scorer — used as fallback if Haiku API is unavailable."""
    msg_lower = message.lower()
    score = 0.0
    for kw in keywords:
        if kw.lower() in msg_lower:
            score += len(kw.split())
    return score


def _find_faq_keyword(message: str) -> dict | None:
    """Keyword fallback — silent backup, only used if Haiku call fails."""
    best_score, best_faq = 0.0, None
    for faq in _FAQS:
        score = _keyword_score(message, faq["keywords"])
        if score > best_score:
            best_score = score
            best_faq = faq
    return best_faq if best_score >= 1.0 else None


def find_faq(message: str) -> dict | None:
    """
    Find the best FAQ for a message.
    Primary: Haiku semantic match (understands natural language).
    Fallback: keyword scoring (if API unavailable).
    """
    result = _find_faq_semantic(message)
    if result is not None:
        return result
    print("[responder] Falling back to keyword match")
    return _find_faq_keyword(message)


def find_helpjuice_redirect(message: str) -> dict | None:
    """Find the best HelpJuice redirect for a message."""
    best_score, best_redirect = 0.0, None
    for redirect in _HELPJUICE_REDIRECTS:
        score = _keyword_score(message, redirect["keywords"])
        if score > best_score:
            best_score = score
            best_redirect = redirect
    return best_redirect if best_score >= 1.0 else None


# ── Response formatters ────────────────────────────────────────────────────────

def _format_faq_response(faq: dict) -> str:
    """Format a FAQ answer for SMS — tight, direct, no fluff."""
    parts = [faq["answer"]]
    if faq.get("next_step"):
        parts.append(f"Next: {faq['next_step']}")
    return "\n".join(parts)


_ESCALATION_MSG = (
    "This one's specific enough that you should loop in Wiro directly — "
    "text him for this."
)

_UNCLEAR_MSG = (
    "Can you give me a bit more context? What's the situation?"
)

_COACHING_CONTEXT_REQUEST = (
    "Happy to help with that. Send me a screenshot of the conversation "
    "and a quick draft of what you're thinking of saying — I'll sharpen it up."
)

# ── Claude system prompt (SMS-optimized, sounds like Wiro) ────────────────────

_SYSTEM_PROMPT = """\
You are a sales support assistant for Fresh Prints campus clothing sales reps (CMs).
You respond via SMS, so keep every reply under 400 characters — tight, direct, no fluff.
You sound like an experienced BDM who knows the business inside out.
Use plain language. No corporate speak. No hedging. Just the answer.

Key rules you always follow:
- GPM above 40%: place the order, no approval needed
- GPM 38-40%: put it on the quoting approval doc first
- GPM below 38%: still put on approval doc, less likely to get approved — try cheaper blank, remove a color, switch print type first
- A 9% discount typically moves GPM from ~45% to ~40%. A 12.2% discount gets to ~38%.
- Screen print minimum: 12 units (below 12 = no commission)
- Embroidery/DTG minimum: 1 unit
- Max group order link duration: 30 days
- To extend a close date: ops triage chat with order number + new date
- To rush a proof: helpform + ops triage chat with proof number, order value, due date, and reason
- Reimbursements: email finance@freshprints.com with receipt + Venmo, CC Wiro
- If you don't know: say "Text Wiro for this one" — never make something up

When a CM is stuck on pricing or looking for a cheaper product option:
- FIRST ask if they've already checked HelpJuice for options in that price range
- Empower them to find the answer before assuming it can't be done
- Only escalate after they've done their homework

When a CM mentions a large price gap (client wants a price far below what's showing):
- Ask if they've checked HelpJuice for a cheaper product option at that price point
- Suggest: cheaper blank garment, different print type, lower qty tier workaround

Format:
[Direct answer in 1-2 sentences]
[Next step if relevant — 1 sentence max]

Never write more than 3 sentences total.
"""


def generate_claude_response(message: str, history: list, context: str = "") -> str:
    """Use Claude Sonnet for coaching/nuanced responses."""
    messages = []

    # Add conversation history
    for m in history[-8:]:  # Last 8 turns max
        role = "user" if m["role"] == "cm" else "assistant"
        messages.append({"role": role, "content": m["content"]})

    # Add the current message (with any injected context)
    user_content = message
    if context:
        user_content = f"{context}\n\nCM message: {message}"

    messages.append({"role": "user", "content": user_content})

    try:
        response = _client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=200,  # ~400 chars — keeps SMS tight
            system=_SYSTEM_PROMPT,
            messages=messages
        )
        return response.content[0].text.strip()
    except Exception as e:
        print(f"[responder] Claude error: {e}")
        return "Text Wiro on this one — something went wrong on my end."


# ── Main router ────────────────────────────────────────────────────────────────

def generate_response(
    message: str,
    classification: str,
    history: list
) -> tuple[str, str | None, bool]:
    """
    Generate the response for a given classification.

    Returns:
        (response_text, faq_id, escalated)
    """

    # ── ESCALATION ────────────────────────────────────────────────────────────
    if classification == "ESCALATION":
        return _ESCALATION_MSG, None, True

    # ── FAQ ───────────────────────────────────────────────────────────────────
    if classification == "FAQ":
        faq = find_faq(message)
        if faq:
            return _format_faq_response(faq), faq["id"], False
        # Fallback: no FAQ match — let Claude handle it with the system prompt
        response = generate_claude_response(message, history)
        return response, None, False

    # ── HELPJUICE ─────────────────────────────────────────────────────────────
    if classification == "HELPJUICE":
        # Try live HelpJuice API search first
        result = helpjuice.search(message)
        return result, None, False

    # ── COACHING ──────────────────────────────────────────────────────────────
    if classification == "COACHING":
        # Check if the CM already provided context (screenshot / draft in prior messages)
        # If the last assistant message already asked for context, go ahead and coach
        last_assistant = next(
            (m["content"] for m in reversed(history) if m["role"] == "assistant"),
            ""
        )
        already_asked_for_context = "screenshot" in last_assistant.lower() or "draft" in last_assistant.lower()

        if already_asked_for_context:
            # They've (presumably) sent context — give coaching response
            response = generate_claude_response(message, history)
            return response, None, False
        else:
            # First time asking a coaching question — gather context
            return _COACHING_CONTEXT_REQUEST, None, False

    # ── UNCLEAR ───────────────────────────────────────────────────────────────
    return _UNCLEAR_MSG, None, False
