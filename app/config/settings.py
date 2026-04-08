import os

from dotenv import load_dotenv

load_dotenv()

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4.1-mini")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
MODEL_TEMPERATURE = float(os.getenv("MODEL_TEMPERATURE", "0"))
LANGSMITH_ENABLED = os.getenv("LANGSMITH_ENABLED", "1") == "1"
DEFAULT_APPOINTMENT_DURATION = int(os.getenv("DEFAULT_APPOINTMENT_DURATION", "60"))
TIMEZONE = os.getenv("TIMEZONE", "America/Argentina/Buenos_Aires")
