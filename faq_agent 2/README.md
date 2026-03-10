# Fresh Prints FAQ Agent

SMS-based FAQ agent for Campus Managers. CMs text this number and get instant answers to common questions — no Wiro required for the top 80% of questions.

## How it works

```
CM texts in → Twilio → Flask server → Classifier → FAQ lookup or Claude → Response → Twilio → CM
```

Every interaction is logged to SQLite so you can review what's working and what's failing.

---

## Setup (one time)

### 1. Get your accounts

- **Twilio**: [twilio.com](https://twilio.com) → Create account → Buy a phone number (~$1/month)
- **Anthropic**: [console.anthropic.com](https://console.anthropic.com) → Get API key
- **Railway**: [railway.app](https://railway.app) → Free hosting

### 2. Clone and configure

```bash
git clone <your-repo>
cd faq_agent

cp .env.example .env
# Fill in your API keys in .env
```

### 3. Deploy to Railway

1. Push code to GitHub
2. Go to railway.app → New Project → Deploy from GitHub
3. Add environment variables (copy from .env)
4. Railway gives you a URL like `https://your-app.railway.app`

### 4. Connect Twilio to your server

1. Go to Twilio Console → Phone Numbers → Your number
2. Under "Messaging", set the webhook URL to:
   `https://your-app.railway.app/sms`
3. Method: HTTP POST

That's it. Text your Twilio number to test.

---

## Test it locally first

```bash
pip install -r requirements.txt
cp .env.example .env  # fill in your keys

python app.py
# Server runs on http://localhost:5000
```

Use [ngrok](https://ngrok.com) to expose localhost to Twilio for local testing:
```bash
ngrok http 5000
# Copy the https URL → paste into Twilio webhook
```

---

## Review logs

Go to `https://your-app.railway.app/logs` in your browser to see:
- Every inbound message and how it was classified
- Whether it was answered from the FAQ or escalated
- All escalations highlighted in yellow

Use this to tune the agent — if you see a FAQ question that got classified wrong, add its keywords to `data/knowledge_base.json`.

---

## Add or update FAQ answers

Edit `data/knowledge_base.json`. Each FAQ entry has:

```json
{
  "id": "unique_id",
  "category": "group_order_link",
  "keywords": ["extend", "close date", "new date"],
  "answer": "Email logistics with the order number and new close date.",
  "next_step": "Subject line: 'Extend Close Date - Order #[number]'"
}
```

- **keywords**: words/phrases that trigger this FAQ match
- **answer**: the exact response sent to the CM (keep under 300 chars)
- **next_step**: optional follow-up action (shown after the answer)

---

## File structure

```
faq_agent/
├── app.py              ← Flask webhook, routes
├── classifier.py       ← Message routing (FAQ/COACHING/HELPJUICE/ESCALATION)
├── responder.py        ← Response generation
├── database.py         ← SQLite memory + logging
├── data/
│   └── knowledge_base.json  ← All FAQ answers + HelpJuice redirects + escalation triggers
├── requirements.txt
├── Procfile            ← For Railway deployment
└── .env.example        ← Copy to .env with your keys
```

---

## Message categories

| Category | What it means | What the agent does |
|----------|--------------|---------------------|
| FAQ | Always same answer | Returns answer directly from knowledge base |
| COACHING | Needs judgment/context | Asks for screenshot + draft, then coaches |
| HELPJUICE | Variable, exists in docs | Returns HelpJuice link + search tip |
| ESCALATION | Crisis or high-stakes | "Text Wiro directly for this one" |
| UNCLEAR | Too vague | Asks a clarifying question |

---

## V2 roadmap

- [ ] MMS support (receive screenshots for coaching flow)
- [ ] RAG over 200k iMessage dataset for better FAQ matching
- [ ] Thoughtspot integration for account-context coaching
- [ ] CM name recognition from sessions table
- [ ] Weekly summary email of top escalated questions
