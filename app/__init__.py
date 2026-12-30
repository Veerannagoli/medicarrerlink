import os
from dotenv import load_dotenv
from flask import Flask, render_template
from .extensions import db, migrate, csrf

def create_app(test_config=None):
    load_dotenv()
    url = os.getenv("DATABASE_URL")
    if not url and os.getenv("DB_NAME"):
        from sqlalchemy.engine import URL
        url = URL.create("mysql+pymysql", os.getenv("DB_USER"), os.getenv("DB_PASSWORD"), os.getenv("DB_HOST","localhost"),
            int(os.getenv("DB_PORT") or 3306), os.getenv("DB_NAME"), {"charset":"utf8mb4"}).render_as_string(hide_password=False)
    app = Flask(__name__)
    app.config.update(SECRET_KEY=os.getenv("SECRET_KEY"), SQLALCHEMY_DATABASE_URI=url,
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True}, SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "1") == "1")
    app.config["RAZORPAY"] = (os.getenv("RAZORPAY_KEY_ID"), os.getenv("RAZORPAY_KEY_SECRET"))
    app.config["JOB_FEE_PAISE"] = int(os.getenv("JOB_FEE_PAISE") or 49900)
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
    app.config["RESUME_DIR"] = os.getenv("RESUME_DIR") or os.path.join(app.instance_path, "resumes")
    if os.getenv("DB_CA_CERT") and url and url.startswith("mysql"):
        import ssl
        app.config["SQLALCHEMY_ENGINE_OPTIONS"]["connect_args"] = {"ssl": ssl.create_default_context(cadata=os.getenv("DB_CA_CERT").replace("\\n", "\n"))}
    app.config.update(test_config or {})
    if not app.config["SECRET_KEY"] or not app.config["SQLALCHEMY_DATABASE_URI"]:
        raise RuntimeError("Set SECRET_KEY and DATABASE_URL (see .env.example)")
    db.init_app(app); migrate.init_app(app, db); csrf.init_app(app)
    from .main.routes import bp
    from ...app import models
    app.register_blueprint(bp)
    from .auth.routes import bp as auth_bp, init_auth
    init_auth(app); app.register_blueprint(auth_bp)
    from .admin.routes import bp as admin_bp
    app.register_blueprint(admin_bp)

    from .portal.routes import bp as portal_bp
    app.register_blueprint(portal_bp)

    @app.cli.command("seed")
    def seed():
        """Add roles and categories. Safe to repeat."""
        for n in ("candidate", "employer", "admin"):
            if not db.session.scalar(db.select(models.Role).filter_by(name=n)): db.session.add(models.Role(name=n))
        for i, (n, s, ic) in enumerate(models.CATEGORIES):
            if not db.session.scalar(db.select(models.JobCategory).filter_by(slug=s)):
                db.session.add(models.JobCategory(name=n, slug=s, icon=ic, sort_order=i))
        db.session.commit()

    @app.after_request
    def headers(r):
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return r

    @app.errorhandler(404)
    def missing(e): return render_template("errors/404.html"), 404
    for code, text in ((403, "This page is for a different account type. Logout and login again"), (500, "Something went wrong on our side. Please try again"), (413, "File is too large. The limit is 5 MB"), (429, "Too many tries. Wait a minute and try again")):
        app.register_error_handler(code, lambda e, t=text, c=code: (render_template("errors/404.html", text=t), c))
    return app
