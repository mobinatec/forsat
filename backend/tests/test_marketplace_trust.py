from app.business_program_routes import provider_tier


def test_provider_tier_thresholds_are_stable():
    assert provider_tier(0) == "standard"
    assert provider_tier(64.99) == "standard"
    assert provider_tier(65) == "silver"
    assert provider_tier(80) == "gold"
    assert provider_tier(90) == "diamond"
    assert provider_tier(100) == "diamond"
