def test_settings_load_model_defaults(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("EXA_API_KEY", "x")
    monkeypatch.setenv("HUNTER_API_KEY", "x")
    from importlib import reload
    import app.config as c

    reload(c)
    assert c.settings.anthropic_model == "claude-sonnet-4-6"
    assert c.settings.database_url.startswith("postgresql+asyncpg://")
