from medicarrerlink.app.models import User
from tests.test_phase1 import app

def test_register_logout_login(app):
    app.config["WTF_CSRF_ENABLED"] = False
    c = app.test_client()
    data = dict(name="A", email="a@example.test", mobile="9876543210", password="Testpass1", confirm="Testpass1", city="C", state="S", category="1")
    assert c.post("/register", data=data).location.endswith("/account")
    assert User.query.one().password_hash != "Testpass1"
    c.post("/logout")
    assert c.get("/account").status_code == 302
    assert c.post("/login", data=dict(email="a@example.test", password="wrong")).status_code == 200
    assert c.post("/login", data=dict(email="a@example.test", password="Testpass1")).status_code == 302
    c.post("/logout")
    assert b"already exists" in c.post("/register", data=data).data

def test_employer_is_pending(app):
    app.config["WTF_CSRF_ENABLED"] = False
    data = dict(name="H", contact="B", org_type="Clinic", email="h@example.test", mobile="9876543211", password="Testpass1", confirm="Testpass1", city="C", state="S")
    assert app.test_client().post("/register/employer", data=data).status_code == 302
    from medicarrerlink.app.models import Organisation
    assert Organisation.query.one().status == "pending"
