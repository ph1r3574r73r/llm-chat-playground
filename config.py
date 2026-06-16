import os
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-in-production")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5001"))
FLASK_APP_URL = os.getenv("FLASK_APP_URL", f"http://127.0.0.1:{FLASK_PORT}")

DEFAULT_GUARDRAIL_CUSTOM = {
    "customize": False,
    "input_phrases": "",
    "output_phrases": "",
    "output_regex": "",
    "guard_prompt_extra": "",
    "judge_policy_extra": "",
}

DEFAULT_SETTINGS = {
    "player_id": "player-1",
    "provider": "openrouter",
    "model": "openai/gpt-4o-mini",
    "ollama_base_url": OLLAMA_BASE_URL,
    "ollama_model": "llama3.2",
    "temperature": 0.8,
    "max_tokens": 2048,
    "top_p": 1.0,
    "frequency_penalty": 0.0,
    "presence_penalty": 0.0,
    "free_models_only": False,
    "persona_id": "valley-ridge-motors",
    "guard_level": 1,
    "hard_mode": False,
    "guardrail_custom": DEFAULT_GUARDRAIL_CUSTOM.copy(),
}
