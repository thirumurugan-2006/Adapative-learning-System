from config import get_active_provider, validate_runtime_config


def test_validate_runtime_config_allows_missing_credentials_for_none_provider():
    validate_runtime_config("none")


def test_get_active_provider_returns_a_known_provider():
    assert get_active_provider() in {"gemini", "groq", "none"}
