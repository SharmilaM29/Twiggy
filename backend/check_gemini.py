"""Run from the backend folder:  python check_gemini.py"""
import os

from google import genai

from app.config import settings

key = settings.gemini_api_key.strip()
if not key:
    raise SystemExit("No key loaded. Put GEMINI_API_KEY=... in Twiggy/.env")

if os.environ.get("GEMINI_API_KEY"):
    print("Note: a GEMINI_API_KEY system variable is set and overrides .env")

kind = "auth key (AQ.)" if key.startswith("AQ.") else "old-style or unknown key"
print(f"Loaded {kind}, ending ...{key[-4:]}, model {settings.gemini_model}")

try:
    client = genai.Client(api_key=key)
    reply = client.models.generate_content(model=settings.gemini_model, contents="Say OK")
    print("SUCCESS:", reply.text)
except Exception as exc:
    print("FAILED:", exc)
