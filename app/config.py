import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///fipl.db")
SECRET_KEY = os.getenv("SECRET_KEY", "change-me")
HTTPS_ONLY = os.getenv("HTTPS_ONLY", "false").lower() == "true"   # set true once deployed behind HTTPS
SESSION_HOURS = int(os.getenv("SESSION_HOURS", "12"))              # one shift
# Signs the audit chain. Keep it secret, keep it the same forever (changing it breaks verification).
# Falls back to SECRET_KEY if not set, but a separate key is better.
AUDIT_KEY = os.getenv("AUDIT_KEY", "") or SECRET_KEY
