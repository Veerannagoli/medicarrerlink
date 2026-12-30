from medicarrerlink.app.models import Organisation
from tests.test_phase1 import app, add_job

def test_admin_login_and_approve(app):
    app.config["WTF_CSRF_ENABLED"] = False
    add_job("Waiting", org_status="pending")
    app.test_cli_runner().invoke(args=["create-admin","--email","boss@example.test","--password","Long-test-pass1"])
    c = app.test_client()
    assert c.get("/admin/").status_code == 302
    creds = dict(email="boss@example.test", password="Long-test-pass1")
    assert c.post("/login", data=creds).status_code == 200
    assert c.post("/admin/login", data=creds).location.endswith("/admin/")
    c.post("/admin/employers/1/approved")
    assert Organisation.query.one().status == "approved"
