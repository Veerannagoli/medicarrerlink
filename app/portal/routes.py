import os, re, uuid
from datetime import date
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user, login_required
from ..auth.routes import limiter
from ..extensions import db
from ..main.routes import live
from ..models import *

bp = Blueprint("portal", __name__)
STAGES = ["submitted", "shortlisted", "interview", "selected", "rejected"]
TYPES = ["Full-Time", "Part-Time", "Contract", "Locum", "Internship"]
MAGIC = {"pdf": b"%PDF", "docx": b"PK", "doc": b"\xd0\xcf\x11\xe0"}

def one(m, **kw): return db.session.scalar(db.select(m).filter_by(**kw))
def many(m, *where): return db.session.scalars(db.select(m).where(*where).order_by(m.id.desc())).all()
def role(): return db.session.get(Role, current_user.role_id).name
def me(kind):
    if role() != kind: abort(403)
    return one(Candidate if kind == "candidate" else Employer, user_id=current_user.id)
def resume_of(cid):
    return db.session.scalar(db.select(CandidateResume).filter_by(candidate_id=cid).order_by(CandidateResume.id.desc()))
def done(msg, anchor=""):
    flash(msg); return redirect(url_for("portal.account") + anchor)

@bp.app_context_processor
def helpers(): return {"user_role": role() if current_user.is_authenticated else None, "resume_of": resume_of,
    "get": db.session.get, "Candidate": Candidate, "User": User, "Job": Job}

@bp.get("/account")
@login_required
def account():
    r = role()
    if r == "admin": return redirect(url_for("admin.dashboard"))
    cats = db.session.scalars(db.select(JobCategory).order_by(JobCategory.sort_order)).all()
    if r == "candidate":
        c = me(r)
        return render_template("portal/candidate.html", c=c, cats=cats, resume=resume_of(c.id), apps=many(Application, Application.candidate_id == c.id))
    org = one(Organisation, employer_id=me(r).id)
    jobs = many(Job, Job.organisation_id == org.id)
    apps = many(Application, Application.job_id.in_([j.id for j in jobs])) if org.status == "approved" else []
    return render_template("portal/employer.html", org=org, jobs=jobs, apps=apps, cats=cats, stages=STAGES, types=TYPES, today=date.today().isoformat())

@bp.post("/account/profile")
@login_required
def profile():
    c, f = me("candidate"), request.form
    if not f.get("full_name", "").strip(): return done("Enter your full name.")
    for k, n in (("full_name", 150), ("city", 100), ("state", 100), ("specialisation", 150), ("summary", 2000)):
        setattr(c, k, f.get(k, "").strip()[:n])
    cat = f.get("category_id", type=int)
    c.category_id = cat if cat and db.session.get(JobCategory, cat) else None
    x = f.get("total_experience", type=float)
    c.total_experience = x if x is not None and 0 <= x <= 60 else None
    db.session.commit(); return done("Profile saved.")

@bp.post("/account/resume")
@login_required
def upload():
    c, file = me("candidate"), request.files.get("resume")
    name = file.filename if file else ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    data = file.read() if ext in MAGIC else b""
    if not data or not data.startswith(MAGIC[ext]): return done("Upload a PDF, DOC or DOCX file.")
    stored = f"{uuid.uuid4().hex}.{ext}"
    os.makedirs(current_app.config["RESUME_DIR"], exist_ok=True)
    with open(os.path.join(current_app.config["RESUME_DIR"], stored), "wb") as out: out.write(data)
    db.session.add(CandidateResume(candidate_id=c.id, stored_name=stored, original_name=name[-200:], size_bytes=len(data)))
    db.session.commit(); return done("Resume uploaded. Employers you apply to can now see it.")

@bp.get("/resume/<int:resume_id>")
@login_required
def resume(resume_id):
    r = db.get_or_404(CandidateResume, resume_id); kind = role()
    ok = kind == "admin" or (kind == "candidate" and me(kind).id == r.candidate_id)
    if kind == "employer":
        org = one(Organisation, employer_id=me(kind).id)
        ok = org.status == "approved" and db.session.scalar(db.select(Application.id).join(Job, Job.id == Application.job_id)
            .where(Job.organisation_id == org.id, Application.candidate_id == r.candidate_id).limit(1)) is not None
    if not ok: abort(403)
    return send_from_directory(current_app.config["RESUME_DIR"], r.stored_name, as_attachment=True, download_name=r.original_name)

@bp.post("/jobs/<int:job_id>/apply")
@login_required
def apply(job_id):
    c = me("candidate"); job = db.first_or_404(live().where(Job.id == job_id))
    if not resume_of(c.id): return done("Upload your resume first, then apply.", "#resume")
    if one(Application, job_id=job.id, candidate_id=c.id): return done("You have already applied for this job.", "#applications")
    db.session.add(Application(job_id=job.id, candidate_id=c.id)); db.session.commit()
    return done("Application sent.", "#applications")

@bp.post("/account/jobs")
@login_required
def post_job():
    org = one(Organisation, employer_id=me("employer").id)
    if org.status != "approved": abort(403)
    f = request.form; t = lambda k, n=150: f.get(k, "").strip()[:n]
    cat = f.get("category_id", type=int)
    try: deadline = date.fromisoformat(f["deadline"]) if f.get("deadline") else None
    except ValueError: return done("Enter a valid last date.", "#post")
    nums = {k: f.get(k, type=int) for k in ("min_experience", "max_experience", "salary_min", "salary_max", "openings")}
    if not all((t("title"), t("description"), t("city"), t("state"))) or not cat or not db.session.get(JobCategory, cat) or f.get("employment_type") not in TYPES:
        return done("Fill in all required job fields.", "#post")
    if any(v is not None and not 0 <= v <= 100_000_000 for v in nums.values()) or (deadline and deadline < date.today()):
        return done("Check the numbers and the last date.", "#post")
    for lo, hi in (("min_experience", "max_experience"), ("salary_min", "salary_max")):
        if None not in (nums[lo], nums[hi]) and nums[lo] > nums[hi]: return done("A minimum is higher than its maximum.", "#post")
    nums["openings"] = nums["openings"] or 1
    job = Job(organisation_id=org.id, category_id=cat, title=t("title", 200), specialisation=t("specialisation"), description=t("description", 5000),
        qualifications=t("qualifications", 2000), city=t("city", 100), state=t("state", 100), employment_type=f["employment_type"],
        deadline=deadline, status="draft", **nums)
    if not payments.enabled(): job.status, job.published_at = "published", now()
    db.session.add(job); db.session.commit()
    if job.status == "draft": return redirect(url_for("portal.pay", job_id=job.id))
    return done("Job published.", "#jobs")

@bp.post("/account/jobs/<int:job_id>/close")
@login_required
def close_job(job_id):
    org = one(Organisation, employer_id=me("employer").id); job = db.get_or_404(Job, job_id)
    if job.organisation_id != org.id: abort(403)
    job.status = "closed"; db.session.commit(); return done("Job closed.", "#jobs")

@bp.post("/account/applications/<int:app_id>")
@login_required
def stage(app_id):
    org = one(Organisation, employer_id=me("employer").id); a = db.get_or_404(Application, app_id)
    if org.status != "approved" or db.session.get(Job, a.job_id).organisation_id != org.id: abort(403)
    if request.form.get("status") not in STAGES: abort(400)
    a.status = request.form["status"]; db.session.commit(); return done("Application updated.", "#applicants")

@bp.route("/contact", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def contact():
    if request.method == "POST":
        f = {k: v.strip() for k, v in request.form.items()}
        if all(f.get(k) for k in ("name", "email", "subject", "message")) and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", f["email"]):
            db.session.add(ContactMessage(name=f["name"][:150], email=f["email"][:190], mobile=f.get("mobile", "")[:15], subject=f["subject"][:200], message=f["message"][:3000]))
            db.session.commit(); flash("Message sent."); return redirect(url_for("portal.contact"))
        flash("Fill in name, a valid email, subject and message.")
    return render_template("pages/contact.html")

from . import payments
