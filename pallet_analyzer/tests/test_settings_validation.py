import importlib

import pytest


def test_settings_requires_strong_secret_outside_dev(monkeypatch):
    monkeypatch.setenv("PMA_ENV", "prod")
    monkeypatch.delenv("PMA_APP_SECRET", raising=False)
    import web_api.settings as s

    with pytest.raises(RuntimeError):
        importlib.reload(s).load_settings()


def test_settings_dev_allows_default_secret(monkeypatch):
    monkeypatch.setenv("PMA_ENV", "dev")
    monkeypatch.delenv("PMA_APP_SECRET", raising=False)
    import web_api.settings as s

    out = importlib.reload(s).load_settings()
    assert out.app_secret == "dev-secret-change-me"
