import io
from medicarrerlink.app.models import *
from medicarrerlink.app import create_app
from medicarrerlink.app.extensions import db

def test_resume_reaches_employer(tmp_path):
    app = create_app({"SECRET_KEY": "t", "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path}/t.db", "TESTING": True, "WTF_CSRF_ENABLED": False, "RAZORPAY": (None, None), "RESUME_DIR": str(tmp_path)})
    with app.app_context(): db.create_all(); app.test_cli_runner().invoke(args=["seed"])
    boss, cand = app.test_client(), app.test_client()
    base = dict(password="Testpass1", confirm="Testpass1", city="C", state="S")
    boss.post("/register/employer", data=dict(base, name="H", contact="B", org_type="Clinic", email="h@x.test", mobile="9876543211"))
    with app.app_context(): Organisation.query.one().status = "approved"; db.session.commit()
    boss.post("/account/jobs", data=dict(title="Staff Nurse", category_id="2", employment_type="Full-Time", city="C", state="S", description="d"))
    cand.post("/register", data=dict(base, name="Asha", email="a@x.test", mobile="9876543210", category="2"))
    cand.post("/account/resume", data={"resume": (io.BytesIO(b"%PDF-1.4 test"), "cv.pdf")})
    cand.post("/jobs/1/apply")
    assert b"Asha" in boss.get("/account").data
    assert boss.get("/resume/1").data.startswith(b"%PDF")
    assert app.test_client().get("/resume/1").status_code == 302
    for c in (boss, cand, app.test_client()):
        for url in ("/", "/about", "/contact", "/jobs/1", "/login", "/pricing"): assert c.get(url).status_code == 200
    app.test_cli_runner().invoke(args=["create-admin", "--email", "z@x.test", "--password", "Long-test-pass1"])
    admin = app.test_client(); admin.post("/admin/login", data=dict(email="z@x.test", password="Long-test-pass1"))
    assert b"Asha" in admin.get("/admin/").data
