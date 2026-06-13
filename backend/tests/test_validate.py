import pytest

from app.domain.validate import DomainError, validate_domain


def test_malformed_rejected():
    with pytest.raises(DomainError):
        validate_domain("not a domain!!")


def test_normalizes_scheme_and_path():
    assert validate_domain("https://Stripe.com/pricing") == "stripe.com"


def test_strips_www_and_email_prefix():
    assert validate_domain("www.stripe.com") == "stripe.com"
    assert validate_domain("careers@stripe.com") == "stripe.com"


def test_dead_domain_rejected(monkeypatch):
    import app.domain.validate as v

    monkeypatch.setattr(v, "_resolves", lambda host: False)
    with pytest.raises(DomainError):
        validate_domain("this-domain-does-not-exist-zzz.com")


def test_resolving_domain_accepted(monkeypatch):
    import app.domain.validate as v

    monkeypatch.setattr(v, "_resolves", lambda host: True)
    assert validate_domain("example.com") == "example.com"
