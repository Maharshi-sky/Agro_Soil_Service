import os
from pathlib import Path
from dotenv import load_dotenv

# Force load .env file
env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=env_path)

class Config:
    PORT = int(os.getenv("PORT", 5001))
    DEBUG = os.getenv("FLASK_DEBUG", "True").lower() in ("1", "true", "yes")
    SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()

print(f"🔍 SUPABASE_URL: {Config.SUPABASE_URL}")
print(f"🔍 SUPABASE_KEY: {Config.SUPABASE_KEY[:15]}... (Length: {len(Config.SUPABASE_KEY)})")

if not Config.SUPABASE_URL or not Config.SUPABASE_KEY:
    raise ValueError("❌ Missing SUPABASE_URL or SUPABASE_KEY in .env file!")