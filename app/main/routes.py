import os
from datetime import date
from flask import Blueprint, render_template, request
from sqlalchemy import func, or_
from ..extensions import db
from ..models import Job, JobCategory, Organisation
bp=Blueprint("main",__name__)

def live():
    """Only published, unexpired jobs from approved employers."""
    return (db.select(Job).join(Job.organisation).where(Job.status=="published",Organisation.status=="approved",
            or_(Job.deadline.is_(None),Job.deadline>=date.today())).order_by(Job.published_at.desc(),Job.id.desc()))

@bp.get("/")
def home():
    cats=db.session.scalars(db.select(JobCategory).where(JobCategory.is_active).order_by(JobCategory.sort_order)).all()
    sub=live().order_by(None).subquery()
    counts=dict(db.session.execute(db.select(sub.c.category_id,func.count()).group_by(sub.c.category_id)).all())
    return render_template("home.html",cats=cats,counts=counts,jobs=db.session.scalars(live().limit(6)).all())

@bp.get("/<any(courses,events,library):kind>")
def learn(kind):
    return render_template("learn.html",kind=kind,q=request.args.get("q","").strip()[:100])

@bp.get("/jobs")
def jobs():
    q,city,cat=(request.args.get(k,"").strip()[:100] for k in ("q","city","category"))
    s=live()
    if q: s=s.where(or_(Job.title.contains(q,autoescape=True),Job.specialisation.contains(q,autoescape=True),Job.qualifications.contains(q,autoescape=True)))
    if city: s=s.where(Job.city.contains(city,autoescape=True))
    if cat: s=s.join(Job.category).where(JobCategory.slug==cat)
    return render_template("jobs.html",page=db.paginate(s,per_page=10,error_out=False),q=q,city=city,category=cat)

@bp.get("/jobs/<int:job_id>")
def job(job_id):
    return render_template("job.html",job=db.first_or_404(live().where(Job.id==job_id)))

@bp.get("/<any(employers,pricing,about,privacy,terms):name>")
def page(name):
    fee=int(os.getenv("JOB_FEE_PAISE") or 49900)//100
    return render_template("pages/page.html",name=name,fee=fee)
