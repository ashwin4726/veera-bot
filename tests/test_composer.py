from app.composer.facts import build_facts
from app.composer.fallback import compose_fallback
from app.composer.validator import validate


def test_fallback_respects_number_and_url_rules():
    category = {
        "slug": "dentists",
        "voice": {"tone": "peer_clinical", "vocab_taboo": ["guaranteed"]},
        "digest": [],
        "offer_catalog": [{"title": "Dental Cleaning @ ₹299"}],
    }
    merchant = {
        "merchant_id": "m1",
        "category_slug": "dentists",
        "identity": {"name": "Meera Clinic", "owner_first_name": "Meera",
                     "languages": ["en"]},
        "performance": {"views": 2410, "calls": 18, "ctr": 0.021,
                        "delta_7d": {"views_pct": 0.18}},
        "offers": [{"title": "Dental Cleaning @ ₹299", "status": "active"}],
    }
    trigger = {
        "id": "tr1", "scope": "merchant", "kind": "perf_dip",
        "merchant_id": "m1", "payload": {"metric": "calls", "delta_pct": -0.18},
        "suppression_key": "perf:m1",
    }
    facts = build_facts(category, merchant, trigger)
    result = compose_fallback(facts)
    assert result["body"]
    assert not validate(result["body"], result["cta"], facts)


def test_url_and_taboo_validation():
    facts = build_facts(
        {"slug": "dentists", "voice": {"vocab_taboo": ["guaranteed"]}},
        {"merchant_id": "m1", "category_slug": "dentists", "identity": {"languages": ["en"]}},
        {"kind": "generic", "payload": {}},
    )
    assert "contains a URL" in "\n".join(validate(
        "Visit https://example.com today.", "none", facts))
    assert any("taboo" in issue for issue in validate(
        "This is guaranteed.", "none", facts))
