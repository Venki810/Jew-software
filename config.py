"""JBSM configuration. Override anything with environment variables."""
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


# Serverless hosts (Vercel/AWS Lambda) have a READ-ONLY project folder; only /tmp is writable.
SERVERLESS = bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))
BUNDLED_DB = os.path.join(BASE_DIR, "database.db")


class Config:
    SERVERLESS = SERVERLESS
    BUNDLED_DB = BUNDLED_DB
    # IMPORTANT: set a long random SECRET_KEY in production (export JBSM_SECRET=...)
    SECRET_KEY = os.environ.get("JBSM_SECRET", "dev-change-me-jbsm-secret")
    DATABASE = os.environ.get("JBSM_DB", "/tmp/jbsm.db" if SERVERLESS else BUNDLED_DB)
    BACKUP_DIR = "/tmp/backups" if SERVERLESS else os.path.join(BASE_DIR, "backups")
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 24 * 30      # "Remind me" = 30 days
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 64 * 1024 * 1024               # restore upload limit
    # Fingerprint: 1 = allow the "demo thumb code" fallback when no USB scanner
    # is detected. Set JBSM_FP_DEMO=0 in production.
    FP_DEMO = os.environ.get("JBSM_FP_DEMO", "1") == "1"
    MAX_FAILED_LOGINS = 5
    LOCKOUT_SECONDS = 300
