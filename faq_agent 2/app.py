"""
app.py — Fresh Prints FAQ Agent
--------------------------------
Main Flask application. Twilio sends POST requests to /sms when a CM texts in.
The /logs endpoint lets you review recent interactions without touching the database.
"""

import os
import json
import logging
from flask import Flask, request, Response, jsonify
from twilio.twiml.messaging_response import MessagingResponse

from database import Database
from classifier import classify
from responder import generate_response

# ── Setup ──────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger(__name__)

app = Flask(__name__)
db = Database()

# ── Wiro's real phone number — escalations get flagged here ───────────────────
WIRO_PHONE = os.environ.get("WIRO_PHONE_NUMBER", "")


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.route("/health", methods=["GET"])
def health():
    """Railway / Render health check endpoint."""
    return "OK", 200


@app.route("/sms", methods=["POST"])
def sms_webhook():
    """
    Main webhook — Twilio calls this for every inbound SMS.
    Flow:
      1. Extract phone number + message from Twilio request
      2. Fetch recent conversation history from SQLite
      3. Classify the message (FAQ / COACHING / HELPJUICE / ESCALATION / UNCLEAR)
      4. Generate response
      5. Store both messages + log the interaction
      6. Return TwiML response to Twilio
    """
    phone_number = request.form.get("From", "").strip()
    message_body = request.form.get("Body", "").strip()

    if not phone_number or not message_body:
        return Response("<Response></Response>", mimetype="application/xml")

    log.info(f"Inbound [{phone_number}]: {message_body[:80]}")

    # 1. Get conversation history
    history = db.get_recent_messages(phone_number, limit=10)

    # 2. Classify
    classification = classify(message_body, history)
    log.info(f"  → classified as: {classification}")

    # 3. Generate response
    response_text, faq_id, escalated = generate_response(
        message_body, classification, history
    )

    # 4. Store messages + log
    db.store_message(phone_number, "cm", message_body)
    db.store_message(phone_number, "assistant", response_text)
    db.log_interaction(
        phone_number=phone_number,
        inbound=message_body,
        classification=classification,
        response=response_text,
        faq_id=faq_id,
        faq_hit=(faq_id is not None),
        escalated=escalated
    )

    log.info(f"  → response ({len(response_text)} chars): {response_text[:80]}")

    # 5. Return TwiML
    resp = MessagingResponse()
    resp.message(response_text)
    return Response(str(resp), mimetype="application/xml")


@app.route("/logs", methods=["GET"])
def view_logs():
    """
    Simple review endpoint — see recent interactions.
    Hit this in your browser to spot failures and tune the agent.

    Optional query params:
      ?limit=50          (default 50)
      ?escalated=true    (only show escalations)
    """
    limit = int(request.args.get("limit", 50))
    only_escalated = request.args.get("escalated", "").lower() == "true"

    if only_escalated:
        logs = db.get_escalations(limit=limit)
    else:
        logs = db.get_recent_logs(limit=limit)

    # Simple HTML table for readability
    rows = "".join(
        f"""<tr style="background:{'#fff3cd' if r.get('escalated') else 'white'}">
            <td>{r.get('timestamp','')[:16]}</td>
            <td>{r.get('phone_number','')[-4:]}</td>
            <td><b>{r.get('classification','')}</b></td>
            <td>{r.get('inbound','')[:80]}</td>
            <td>{r.get('response_sent','')[:100]}</td>
            <td>{'✓' if r.get('faq_hit') else ''}</td>
            <td>{'⚑' if r.get('escalated') else ''}</td>
        </tr>"""
        for r in logs
    )
    html = f"""
    <html><body style="font-family:sans-serif;font-size:13px">
    <h2>FAQ Agent Logs — last {limit}</h2>
    <p><a href="/logs?escalated=true">Show escalations only</a> | <a href="/logs">Show all</a></p>
    <table border="1" cellpadding="4" cellspacing="0" style="border-collapse:collapse;width:100%">
      <tr style="background:#1F4E79;color:white">
        <th>Time</th><th>Number</th><th>Class</th>
        <th>Inbound</th><th>Response</th><th>FAQ Hit</th><th>Escalated</th>
      </tr>
      {rows}
    </table>
    </body></html>
    """
    return html, 200


# ── Run ────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
