import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///fipl.db")
SECRET_KEY = os.getenv("SECRET_KEY", "change-me")
HTTPS_ONLY = os.getenv("HTTPS_ONLY", "false").lower() == "true"   # set true once deployed behind HTTPS
SESSION_HOURS = int(os.getenv("SESSION_HOURS", "12"))              # one shift
