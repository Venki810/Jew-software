"""Vercel serverless entry point (Flask app exposed as `app`).

If the app fails while starting, the real error is printed to the Vercel logs, and - when the environment
variable JBSM_SHOW_ERRORS=1 is set - also shown in the browser so it can be diagnosed quickly."""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

try:
    from app import app  # noqa: F401  (Vercel looks for the name `app`)
except Exception:                                   # pragma: no cover - only on a broken deployment
    err = traceback.format_exc()
    print("JBSM STARTUP FAILED:\n" + err, file=sys.stderr, flush=True)
    from flask import Flask, Response
    app = Flask(__name__)

    @app.route("/", defaults={"p": ""})
    @app.route("/<path:p>")
    def failed(p):
        body = err if os.environ.get("JBSM_SHOW_ERRORS") == "1" else \
            "JBSM failed to start. Open Vercel -> Logs for the error (or set JBSM_SHOW_ERRORS=1 to see it here)."
        return Response(body, status=500, mimetype="text/plain")
