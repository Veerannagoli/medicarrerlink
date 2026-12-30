import hashlib, os, re, secrets, smtplib
from datetime import timedelta
from email.message import EmailMessage
from flask import current_app, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash
from ..extensions import db
from ..models import PasswordResetToken, Role, User, now
from .routes import bp, limiter

def digest(t): return hashlib.sha256(t.encode()).hexdigest()

def send(to, link):
    m = EmailMessage(); m["Subject"] = "Reset your MedCareerLink password"; m["To"] = to
    m["From"] = os.getenv("MAIL_FROM") or os.getenv("SMTP_USER")
    m.set_content(f"Open this link within 30 minutes to set a new password:\n{link}\n\nIf you did not ask for this, ignore this email.")
    port = int(os.getenv("SMTP_PORT") or 587)
    with (smtplib.SMTP_SSL if port == 465 else smtplib.SMTP)(os.getenv("SMTP_HOST"), port, timeout=15) as s:
        if port != 465: s.starttls()
        s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASS")); s.send_message(m)

@bp.route("/forgot", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot():
    if request.method == "POST":
        u = db.session.scalar(db.select(User).filter_by(email=request.form.get("email", "").strip().lower()))
        if u and u.is_active and not u.password_hash.startswith("oauth:") and db.session.get(Role, u.role_id).name != "admin":
            token = secrets.token_urlsafe(32)
            db.session.add(PasswordResetToken(user_id=u.id, token_hash=digest(token), expires_at=now() + timedelta(minutes=30))); db.session.commit()
            path = url_for("auth.reset", token=token)
            local = request.host.split(":")[0] in ("127.0.0.1", "localhost")
            base = request.host_url if local else os.getenv("BASE_URL", "")
            try:
                if not base: raise RuntimeError("Set BASE_URL")
                send(u.email, base.rstrip("/") + path)
            except Exception: current_app.logger.exception("Reset email failed")
        flash("If that email has an account, a reset link has been sent.")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot.html")

@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset(token):
    t = db.session.scalar(db.select(PasswordResetToken).filter_by(token_hash=digest(token), used_at=None))
    if not t or t.expires_at < now():
        flash("This link has expired. Ask for a new one."); return redirect(url_for("auth.forgot"))
    if request.method == "POST":
        pw = request.form.get("password", "")
        if len(pw) < 8 or not all(re.search(p, pw) for p in ("[a-z]", "[A-Z]", r"\d")): flash("Password needs 8+ characters with upper case, lower case and a number.")
        elif pw != request.form.get("confirm"): flash("Passwords do not match.")
        else:
            db.session.get(User, t.user_id).password_hash = generate_password_hash(pw)
            for x in db.session.scalars(db.select(PasswordResetToken).filter_by(user_id=t.user_id, used_at=None)): x.used_at = now()
            db.session.commit(); flash("Password changed. You can log in now.")
            return redirect(url_for("auth.login"))
    return render_template("auth/reset.html")
