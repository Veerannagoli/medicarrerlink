import hashlib, hmac
from medicarrerlink.app import create_app
from medicarrerlink.app.extensions import db
from medicarrerlink.app.models import Job, Organisation, Role
from medicarrerlink.app.portal import payments

def test_pay_then_publish_and_missing_role(tmp_path, monkeypatch):
    app = create_app({"SECRET_KEY": "t", "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path}/t.db", "TESTING": True, "WTF_CSRF_ENABLED": False, "RAZORPAY": ("key", "secret")})
    with app.app_context():
        db.create_all(); app.test_cli_runner().invoke(args=["seed"])
        db.session.delete(db.session.scalar(db.select(Role).filter_by(name="candidate"))); db.session.commit()
    monkeypatch.setattr(payments, "razorpay", lambda *a, **k: {"id": "order_1", "amount": 49900, "receipt": "job-1", "status": "created"})
    base = dict(password="Testpass1", confirm="Testpass1", city="C", state="S")
    cand = app.test_client().post("/register?next=/jobs/1", data=dict(base, name="A", email="a@x.test", mobile="9876543210", category="1"))
    assert cand.location == "/jobs/1"
    boss = app.test_client()
    boss.post("/register/employer", data=dict(base, name="H", contact="B", org_type="Clinic", email="h@x.test", mobile="9876543211"))
    with app.app_context(): Organisation.query.one().status = "approved"; db.session.commit()
    r = boss.post("/account/jobs", data=dict(title="Nurse", category_id="2", employment_type="Full-Time", city="C", state="S", description="d"))
    assert r.location.endswith("/pay/1") and boss.get("/pay/1").status_code == 200
    bad = dict(razorpay_order_id="order_1", razorpay_payment_id="pay_1", razorpay_signature="x")
    boss.post("/pay/1/verify", data=bad)
    with app.app_context(): assert Job.query.one().status == "draft"
    boss.post("/pay/1/verify", data=dict(bad, razorpay_signature=hmac.new(b"secret", b"order_1|pay_1", hashlib.sha256).hexdigest()))
    with app.app_context(): assert Job.query.one().status == "published"
