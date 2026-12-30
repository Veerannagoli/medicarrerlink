from medicarrerlink.app.auth import reset
from tests.test_phase1 import app

def test_forgot_and_reset(app, monkeypatch):
    app.config["WTF_CSRF_ENABLED"] = False
    links = []; monkeypatch.setattr(reset, "send", lambda to, link: links.append(link))
    c = app.test_client()
    c.post("/register", data=dict(name="A", email="a@x.test", mobile="9876543210", password="Testpass1", confirm="Testpass1", city="C", state="S", category="1"))
    c.post("/logout")
    c.post("/forgot", data={"email": "a@x.test"})
    path = "/reset/" + links[0].rsplit("/", 1)[1]
    c.post(path, data=dict(password="Newpass123", confirm="Newpass123"))
    assert c.post("/login", data=dict(email="a@x.test", password="Newpass123")).status_code == 302
    assert c.get(path).status_code == 302
