from pathlib import Path

from pma.auth.store import UserStore
from pma.auth.tokens import sign_token, verify_token


def test_create_and_verify_login_and_token(tmp_path: Path):
    db = tmp_path / "app.sqlite3"
    store = UserStore(db)

    uid = store.create_user("user@example.com", "secret123")
    assert uid is not None

    ok = store.verify_login("user@example.com", "secret123")
    bad = store.verify_login("user@example.com", "wrong")
    assert ok is not None
    assert bad is None

    token = sign_token({"user_id": ok["id"], "email": ok["email"], "plan": ok["plan"]}, "test-secret", ttl_seconds=3600)
    payload = verify_token(token, "test-secret")
    assert payload is not None
    assert payload["email"] == "user@example.com"