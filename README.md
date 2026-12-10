# Vera Bot

Vera is a stateful WhatsApp merchant-assistant implemented with one shared deterministic core and thin HTTP/adaptation layers.

## Approach

For every message, Vera resolves the category, merchant, trigger, and optional customer contexts into a FactSheet. Trigger playbooks select the angle and CTA, an optional Claude call composes JSON, hard validation checks provenance and safety, and deterministic templates provide a fallback. The tick planner applies expiry, consent, suppression, opt-out, and one-per-merchant limits. Replies use rule-first classification with cross-conversation merchant state.

## Run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set OPENROUTER_API_KEY in .env to enable the OpenRouter composer.
uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 1
```

The judge simulator's OpenRouter key is separate: setting it in the judge terminal
does not pass it to the bot process. Set `OPENROUTER_API_KEY` in this project's
ignored `.env` file (or export it in the bot's terminal before starting uvicorn).

Load the expanded dataset:

```bash
python scripts/load_dataset.py --base-url http://localhost:8080
```

Generate the offline submission:

```bash
python scripts/make_submission.py
```

## Tradeoffs

The implementation intentionally defaults to deterministic templates when credentials, time, or validation fail, trading maximum polish for zero malformed or fabricated responses. Contexts remain in memory for one-worker statefulness; a production deployment would add an encrypted, tenant-isolated snapshot store. Most useful additional context would be recent 24-hour conversation transcripts, exact appointment/stock inventory, and contact-level consent history.
