from functools import wraps
import click
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from werkzeug.security import check_password_hash, generate_password_hash
from ..auth.routes import limiter, new_user, sign_in
from ..extensions import db
from ..models import AdminLog, ContactMessage, Payment, Candidate, Employer, Job, Organisation, Role, User

bp = Blueprint("admin", __name__, url_prefix="/admin", cli_group=None)

def is_admin(u): return db.session.get(Role, u.role_id).name == "admin"

def admin_only(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if not current_user.is_authenticated: return redirect(url_for("admin.login"))
        if not is_admin(current_user): abort(403)
        return view(*a, **kw)
    return wrapped

@bp.route("/login", methods=["GET","POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if request.method == "POST":
        u = db.session.scalar(db.select(User).filter_by(email=request.form.get("email","").strip().lower()))
        if u and u.is_active and is_admin(u) and check_password_hash(u.password_hash, request.form.get("password","")):
            db.session.add(AdminLog(admin_id=u.id, action="login", ip_address=request.remote_addr)); db.session.commit()
            sign_in(u)
            return redirect(url_for("admin.dashboard"))
        flash("Email or password is incorrect.")
    return render_template("admin/login.html")

@bp.get("/")
@admin_only
def dashboard():
    count = lambda m: db.session.scalar(db.select(db.func.count()).select_from(m))
    stats = {"Candidates": count(Candidate), "Employers": count(Employer), "Jobs": count(Job)}
    orgs = db.session.scalars(db.select(Organisation).order_by(Organisation.status != "pending", Organisation.id.desc()).limit(100)).all()
    latest = lambda m: db.session.scalars(db.select(m).order_by(m.id.desc()).limit(100)).all()
    return render_template("admin/dashboard.html", stats=stats, orgs=orgs, jobs=latest(Job), people=latest(Candidate), messages=latest(ContactMessage), payments=latest(Payment))

@bp.post("/employers/<int:org_id>/<any(approved,rejected,suspended):status>")
@admin_only
def set_status(org_id, status):
    org = db.get_or_404(Organisation, org_id); org.status = status
    db.session.add(AdminLog(admin_id=current_user.id, action=status, target=f"organisation:{org.id}", ip_address=request.remote_addr))
    db.session.commit()
    return redirect(url_for("admin.dashboard") + "#employers")

@bp.post("/jobs/<int:job_id>/close")
@admin_only
def close_job(job_id):
    db.get_or_404(Job, job_id).status = "closed"
    db.session.add(AdminLog(admin_id=current_user.id, action="closed", target=f"job:{job_id}", ip_address=request.remote_addr)); db.session.commit()
    return redirect(url_for("admin.dashboard") + "#jobs")

@bp.cli.command("create-admin")
@click.option("--email", prompt=True)
@click.password_option()
def create_admin(email, password):
    """Create an administrator. The password is typed, never stored in files."""
    if len(password) < 10: raise click.ClickException("Use at least 10 characters.")
    email = email.strip().lower()
    if db.session.scalar(db.select(User).filter_by(email=email)): raise click.ClickException("That email already has an account.")
    new_user("admin", email, generate_password_hash(password)); db.session.commit()
    click.echo("Admin created.")
