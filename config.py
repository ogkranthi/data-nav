import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    FIREWORKS_API_KEY = os.getenv("FIREWORKS_API_KEY", "")
    FIREWORKS_MODEL = os.getenv("FIREWORKS_MODEL", "deepseek-v3p1")
    DB_PATH = os.getenv("DB_PATH", "db/uber_data.db")

    SUPPORTED_MODELS = {
        "deepseek-v3p1": "accounts/fireworks/models/deepseek-v3p1",
        "deepseek-v3p2": "accounts/fireworks/models/deepseek-v3p2",
        "kimi-k2-instruct": "accounts/fireworks/models/kimi-k2-instruct-0905",
        "llama-v3p3-70b": "accounts/fireworks/models/llama-v3p3-70b-instruct",
        "qwen3-coder-480b": "accounts/fireworks/models/qwen3-coder-480b-a35b-instruct",
    }

    # Models that handle function calling / tool use well
    FUNCTION_CALLING_MODELS = {
        "llama-v3p3-70b": "accounts/fireworks/models/llama-v3p3-70b-instruct",
        "qwen3-coder-480b": "accounts/fireworks/models/qwen3-coder-480b-a35b-instruct",
    }

    FIREWORKS_AGENTIC_MODEL = os.getenv("FIREWORKS_AGENTIC_MODEL", "llama-v3p3-70b")
    MAX_AGENTIC_ITERATIONS = int(os.getenv("MAX_AGENTIC_ITERATIONS", "10"))

    @classmethod
    def validate(cls):
        if not cls.FIREWORKS_API_KEY:
            raise ValueError("FIREWORKS_API_KEY not set. Copy .env.example to .env and add your key.")

    @classmethod
    def get_model_id(cls, model_key: str) -> str:
        return cls.SUPPORTED_MODELS.get(model_key, cls.SUPPORTED_MODELS["deepseek-v3p1"])
