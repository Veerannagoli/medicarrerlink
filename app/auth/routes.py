import os, re
from authlib.integrations.flask_client import OAuth
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from ..extensions import db
from ..models import Candidate, Employer, JobCategory, Organisation, Role, User

bp = Blueprint("auth", __name__)
oauth, login_manager = OAuth(), LoginManager()
limiter = Limiter(get_remote_address, storage_uri="memory://")
login_manager.login_view = "auth.login"
User.is_authenticated, User.is_anonymous = True, False
User.is_active = property(lambda u: u.status == "active")
User.get_id = lambda u: str(u.id)
ORG_TYPES = ["Multi-Speciality Hospital","General Hospital","Clinic","Diagnostic Centre","Laboratory","Pharmacy","Nursing Home","Healthcare Company","Other"]
META = {"google": dict(server_metadata_url="https://accounts.google.com/.well-known/openid-configuration", client_kwargs={"scope": "openid email profile"}),
    "facebook": dict(access_token_url="https://graph.facebook.com/oauth/access_token", authorize_url="https://www.facebook.com/dialog/oauth",
        api_base_url="https://graph.facebook.com/", client_kwargs={"scope": "email public_profile"})}
KEYS = {"google": ("GOOGLE_CLIENT_ID","GOOGLE_CLIENT_SECRET"), "facebook": ("FACEBOOK_APP_ID","FACEBOOK_APP_SECRET")}

def init_auth(app):
    login_manager.init_app(app); limiter.init_app(app); oauth.init_app(app)
    app.config["PROVIDERS"] = []
    for name, (i, s) in KEYS.items():
        if os.getenv(i) and os.getenv(s):
            oauth.register(name, client_id=os.getenv(i), client_secret=os.getenv(s), overwrite=True, **META[name])
            app.config["PROVIDERS"].append(name)

@login_manager.user_loader
def load(uid): return db.session.get(User, int(uid))

def sign_in(user):
    session.clear(); login_user(user)
    return redirect(url_for("portal.account"))

def after_login(user):
    home, nxt = sign_in(user), request.args.get("next", "")
    return redirect(nxt) if re.fullmatch(r"/jobs/\d+", nxt) else home

def new_user(role, email, password_hash, mobile=None):
    r = db.session.scalar(db.select(Role).filter_by(name=role))
    if not r:
        r = Role(name=role); db.session.add(r); db.session.flush()
    u = User(role_id=r.id, email=email, mobile=mobile, password_hash=password_hash)
    db.session.add(u); db.session.flush()
    return u

@bp.route("/login", methods=["GET","POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if request.method == "POST":
        u = db.session.scalar(db.select(User).filter_by(email=request.form.get("email","").strip().lower()))
        if u and u.is_active and db.session.get(Role, u.role_id).name != "admin" and check_password_hash(u.password_hash, request.form.get("password","")):
            return after_login(u)
        flash("Email or password is incorrect.")
    return render_template("auth/login.html")

@bp.route("/register", methods=["GET","POST"], defaults={"kind": "candidate"})
@bp.route("/register/<any(candidate,employer):kind>", methods=["GET","POST"])
@limiter.limit("10 per minute", methods=["POST"])
def register(kind):
    cats = db.session.scalars(db.select(JobCategory).order_by(JobCategory.sort_order)).all()
    f = {k: v.strip()[:190] for k, v in request.form.items()}
    if request.method == "POST":
        pw = request.form.get("password","")
        need = ["name","email","mobile","city","state"] + (["org_type","contact"] if kind == "employer" else ["category"])
        error = None
        if not all(f.get(k) for k in need): error = "Fill in all required fields."
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", f["email"]): error = "Enter a valid email address."
        elif not re.fullmatch(r"[6-9]\d{9}", f["mobile"]): error = "Enter a 10-digit Indian mobile number."
        elif len(pw) < 8 or not all(re.search(p, pw) for p in ("[a-z]","[A-Z]",r"\d")): error = "Password needs 8+ characters with upper case, lower case and a number."
        elif pw != request.form.get("confirm"): error = "Passwords do not match."
        elif kind == "employer" and f["org_type"] not in ORG_TYPES: error = "Choose an organisation type."
        elif kind == "candidate" and f["category"] not in [str(c.id) for c in cats]: error = "Choose a category."
        if not error:
            try:
                u = new_user(kind, f["email"].lower(), generate_password_hash(pw), f["mobile"])
                if kind == "candidate":
                    db.session.add(Candidate(user_id=u.id, category_id=int(f["category"]), full_name=f["name"], city=f["city"], state=f["state"]))
                else:
                    e = Employer(user_id=u.id, contact_person=f["contact"]); db.session.add(e); db.session.flush()
                    db.session.add(Organisation(employer_id=e.id, name=f["name"], org_type=f["org_type"], city=f["city"], state=f["state"], website=f.get("website")))
                db.session.commit()
                return after_login(u)
            except IntegrityError:
                db.session.rollback(); error = "An account with this email or mobile already exists."
        flash(error)
    return render_template("auth/register.html", kind=kind, cats=cats, f=f, org_types=ORG_TYPES)

def callback_url(name):
    base = os.getenv("BASE_URL","").rstrip("/")
    path = url_for("auth.callback", name=name)
    return base + path if base else url_for("auth.callback", name=name, _external=True)

@bp.get("/auth/<name>")
def social(name):
    if name not in current_app.config["PROVIDERS"]: abort(404)
    return oauth.create_client(name).authorize_redirect(callback_url(name))

@bp.get("/auth/<name>/callback")
def callback(name):
    if name not in current_app.config["PROVIDERS"]: abort(404)
    try:
        client = oauth.create_client(name); token = client.authorize_access_token()
        if name == "google":
            p = token["userinfo"]; sub = p["sub"]; email = p["email"] if p.get("email_verified") else None
        else:
            p = client.get("me?fields=id,name,email", token=token).json(); sub = p["id"]; email = p.get("email")
    except Exception:
        current_app.logger.exception("Social sign-in failed"); email = None
    if not email:
        flash("Sign-in did not complete. Try again or use email and password.")
        return redirect(url_for("auth.login"))
    email, mark = email.lower(), f"oauth:{name}:{sub}"
    u = db.session.scalar(db.select(User).filter_by(password_hash=mark))
    if not u:
        # Never merge into an existing account by email alone: that allows takeover.
        if db.session.scalar(db.select(User).filter_by(email=email)):
            flash("This email already has an account. Sign in the way you registered.")
            return redirect(url_for("auth.login"))
        u = new_user("candidate", email, mark)
        db.session.add(Candidate(user_id=u.id, full_name=p.get("name") or email)); db.session.commit()
    if not u.is_active: abort(403)
    return sign_in(u)

@bp.post("/logout")
@login_required
def logout():
    logout_user(); session.clear()
    return redirect(url_for("main.home"))

from . import reset
