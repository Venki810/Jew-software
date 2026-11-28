"""JBSM - Jewellery Billing Software Management.   Run:  python app.py"""
import os
from flask import Flask, g
from config import Config
from models import db
from utils import auth as A
from utils.format import inr, wt, amount_in_words


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)
    try:
        os.makedirs(app.config["BACKUP_DIR"], exist_ok=True)
    except OSError:          # read-only host: the folder is created on demand when a backup is made
        pass
    db.init_app(app)

    app.before_request(A.load_user)
    app.before_request(A.check_csrf)

    # Jinja helpers
    app.jinja_env.filters.update(inr=inr, wt=wt, words=amount_in_words)
    app.jinja_env.globals.update(csrf_token=A.csrf_token, can=A.can)

    @app.after_request
    def commit_and_headers(resp):
        # every request is one transaction: commit on success
        conn = g.pop("db", None)
        if conn is not None:
            try:
                if resp.status_code < 400:
                    conn.commit()
                else:
                    conn.rollback()
            finally:
                conn.close()
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "SAMEORIGIN"
        resp.headers["Cache-Control"] = "no-store" if resp.mimetype in ("application/json", "text/html") else resp.headers.get("Cache-Control", "")
        return resp

    @app.route("/healthz")
    def healthz():
        """Open /healthz on your deployment: if this shows JSON, Flask is running and routing correctly."""
        from flask import jsonify, request
        return jsonify(ok=True, serverless=app.config.get("SERVERLESS"), path=request.path, db_ready=os.path.exists(app.config["DATABASE"]))

    from routes.auth import bp as auth_bp
    from routes.pages import bp as pages_bp
    from routes.dashboard import bp as dash_bp
    from routes.crud import bp as crud_bp
    from routes.billing import bp as billing_bp
    from routes.reports import bp as reports_bp
    from routes.admin import bp as admin_bp
    for b in (auth_bp, pages_bp, dash_bp, crud_bp, billing_bp, reports_bp, admin_bp):
        app.register_blueprint(b)
    return app


class _StripVercelPrefix:
    """Vercel may hand the function the rewritten path (/api/index/...) instead of the browser's path.
    Strip that prefix so Flask always sees the real URL (/, /login, /dashboard ...)."""
    PREFIXES = ("/api/index.py", "/api/index")

    def __init__(self, wsgi):
        self.wsgi = wsgi

    def __call__(self, environ, start_response):
        p = environ.get("PATH_INFO", "")
        for pre in self.PREFIXES:
            if p == pre or p.startswith(pre + "/"):
                environ["PATH_INFO"] = p[len(pre):] or "/"
                break
        return self.wsgi(environ, start_response)


app = create_app()
app.wsgi_app = _StripVercelPrefix(app.wsgi_app)

if __name__ == "__main__":
    # debug=False by default; set JBSM_DEBUG=1 while developing
    app.run(host=os.environ.get("JBSM_HOST", "127.0.0.1"), port=int(os.environ.get("JBSM_PORT", 5000)),
            debug=os.environ.get("JBSM_DEBUG") == "1")
