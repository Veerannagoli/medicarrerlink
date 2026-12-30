import hashlib, hmac
import requests
from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import login_required
from ..extensions import db
from ..models import Job, Organisation, Payment, now
from .routes import bp, done, me, one

API = "https://api.razorpay.com/v1/orders"

def enabled(): return all(current_app.config["RAZORPAY"])

def razorpay(method, url, **kw):
    r = requests.request(method, url, auth=current_app.config["RAZORPAY"], timeout=15, **kw)
    r.raise_for_status(); return r.json()

def draft(job_id):
    emp = me("employer"); org = one(Organisation, employer_id=emp.id); job = db.get_or_404(Job, job_id)
    if org.status != "approved" or job.organisation_id != org.id: abort(403)
    return emp, org, job

def publish(job, payment, payment_id=None):
    payment.status, payment.payment_id = "paid", payment_id
    job.status, job.published_at = "published", now()
    db.session.commit()
    return done("Payment received. Your job is now live.", "#jobs")

@bp.get("/pay/<int:job_id>")
@login_required
def pay(job_id):
    emp, org, job = draft(job_id)
    if job.status != "draft" or not enabled(): return done("No payment is needed for this job.", "#jobs")
    try:
        # If money was taken but the browser closed early, publish without charging again.
        for p in db.session.scalars(db.select(Payment).filter_by(employer_id=emp.id, status="created")):
            o = razorpay("GET", f"{API}/{p.order_id}")
            if o["receipt"] == f"job-{job.id}" and o["status"] == "paid": return publish(job, p)
        fee = current_app.config["JOB_FEE_PAISE"]
        order = razorpay("POST", API, json={"amount": fee, "currency": "INR", "receipt": f"job-{job.id}"})
    except requests.RequestException:
        current_app.logger.exception("Razorpay failed")
        return done("Payment service is not reachable. Your job is saved. Try Pay now again.", "#jobs")
    db.session.add(Payment(employer_id=emp.id, order_id=order["id"], amount=fee / 100)); db.session.commit()
    return render_template("portal/pay.html", job=job, org=org, order=order, key=current_app.config["RAZORPAY"][0])

@bp.post("/pay/<int:job_id>/verify")
@login_required
def verify(job_id):
    emp, org, job = draft(job_id); f = request.form
    order_id, payment_id = f.get("razorpay_order_id", ""), f.get("razorpay_payment_id", "")
    p = one(Payment, order_id=order_id, employer_id=emp.id)
    sign = hmac.new(current_app.config["RAZORPAY"][1].encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    if not p or p.status != "created" or job.status != "draft" or not hmac.compare_digest(sign, f.get("razorpay_signature", "")):
        return done("Payment could not be verified. If money was taken, contact us.", "#jobs")
    try: receipt = razorpay("GET", f"{API}/{order_id}")["receipt"]
    except requests.RequestException: return done("Could not confirm yet. Press Pay now to check again.", "#jobs")
    if receipt != f"job-{job.id}": abort(400)
    return publish(job, p, payment_id)
