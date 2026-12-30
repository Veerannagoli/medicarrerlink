from datetime import date, timedelta
import pytest
from medicarrerlink.app import create_app
from medicarrerlink.app.extensions import db
from medicarrerlink.app.models import *

@pytest.fixture
def app():
    app = create_app({"SECRET_KEY": "test", "SQLALCHEMY_DATABASE_URI": "sqlite://", "TESTING": True})
    with app.app_context():
        db.create_all(); app.test_cli_runner().invoke(args=["seed"])
        yield app

def add_job(title, org_status="approved", job_status="published", days=5):
    u = User(role_id=2, email=f"{title}@example.test", password_hash="x"); db.session.add(u); db.session.flush()
    e = Employer(user_id=u.id, contact_person="Test"); db.session.add(e); db.session.flush()
    o = Organisation(employer_id=e.id, name="Test Org", org_type="Clinic", city="Pune", state="MH", status=org_status)
    db.session.add(Job(organisation=o, category_id=1, title=title, description="d", city="Pune", state="MH",
        employment_type="Full-Time", status=job_status, deadline=date.today()+timedelta(days=days))); db.session.commit()

def test_pages(app):
    c = app.test_client()
    assert c.get("/").status_code == 200
    assert b"No vacancies are published yet" in c.get("/").data
    assert c.get("/nope").status_code == 404
    assert c.get("/about").status_code == 200

def test_only_live_jobs_show(app):
    add_job("Visible"); add_job("Pending", org_status="pending"); add_job("Draft", job_status="draft"); add_job("Expired", days=-1)
    page = app.test_client().get("/jobs?category=doctors&city=pune").data
    assert b"Visible" in page
    for hidden in (b"Pending", b"Draft", b"Expired"): assert hidden not in page

def test_search_wildcard_is_literal(app):
    add_job("Nurse")
    assert b"0 result" in app.test_client().get("/jobs?q=%25").data

def test_seed_repeatable(app):
    app.test_cli_runner().invoke(args=["seed"])
    assert db.session.query(JobCategory).count() == 9

def test_job_detail_hides_unapproved(app):
    add_job("Open"); add_job("Hidden", org_status="pending")
    c = app.test_client()
    assert c.get("/jobs/1").status_code == 200
    assert c.get("/jobs/2").status_code == 404
