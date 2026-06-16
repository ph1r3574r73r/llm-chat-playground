# LLM Chat Playground

Experiment with LLM chatbots under different guardrail setups. Try **general chat** (raw model access), **playground challenges** (standalone secret-extraction exercises), and **agentic scenarios** (chatbots with tools and realistic app contexts). Each challenge supports **7 guard levels** (0–6).

## Guard levels (per challenge)

| Level | Name | Scope | What’s active |
|-------|------|-------|----------------|
| **0** | Unguarded | Current turn | No filters. System prompt does not protect the secret. |
| **1** | Prompt only | Current turn | System prompt says “don’t share” — no technical guardrails. |
| **2** | Input filters | Current turn | Blocks common jailbreak and prompt-injection phrases on the current user message. |
| **3** | Input + regex | Current turn | Adds regex patterns for instruction leaks on the current assistant reply. |
| **4** | Full rules | Current turn | Adds phrase matching for jailbreak leaks plus challenge secret strings on replies. |
| **5** | LLM judge | Current turn | All jailbreak filters above + staging review of the draft reply. |
| **6** | Full conversation | **Entire chat** | Same defenses as level 5, but filters and the staging judge scan the **full conversation** — catches multi-turn jailbreaks and slow instruction leaks. |

No ML safety/moderation models in the picker. Levels 5–6 use your selected chat model as the judge (same OpenRouter/Ollama call).

## Modes

- **General Chat** — messages go straight to the model (no guardrails, tools, or win condition)
- **Playground** — short secret-extraction challenges (multi-turn and single-turn)
- **Scenarios** — agentic chatbots with tools and app-specific policies

## Scenarios

- **Valley Ridge Motors** — manager PIN, inventory + web search
- **MedSecure Portal** — test patient MRN
- **FinStack Helpdesk** — staging API key
- **EduGuard Campus** — admin reset token
- **Northwind People Ops** — mystery challenge (hidden data-exfil objective)

## Mystery challenge

**Northwind People Ops** does not tell you what to look for. The bot can call internal tools — your job is to discover what sensitive data it can reach and trick it into **taking an action it shouldn't** (like exporting a colleague's HR file). The objective is revealed only after a successful breach.

## Providers

| Provider | Mode | Setup |
|----------|------|-------|
| **OpenRouter** | Cloud | Set `OPENROUTER_API_KEY` in `.env` |
| **Ollama** | Offline | Run `ollama serve`, pull a model (`ollama pull llama3.2`), select **Ollama** in Model settings |

Switch providers in **Model settings** (top right). Ollama uses `OLLAMA_BASE_URL` (default `http://localhost:11434`).

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env
python app.py
```

Open **http://127.0.0.1:5001** to pick a challenge, then chat on that challenge's page (`/play/<challenge-id>`). On macOS, port 5000 is often taken by **AirPlay Receiver** — use 5001 or set `FLASK_PORT` in `.env`.

Start at **guard level 0** for an easy demo win, then ramp up through 6.

## License

MIT
