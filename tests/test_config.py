import pytest
from pydantic import ValidationError

from bpium_edu.core.config import Settings, UISettings


@pytest.mark.parametrize("token", [None, "", "short"])
def test_production_requires_secret(token):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", api_token=token)


def test_production_valid_configuration():
    config = Settings(
        _env_file=None,
        environment="production",
        api_token="a" * 32,
        cors_origins=["https://example.streamlit.app"],
    )
    assert "a" * 32 not in repr(config)


@pytest.mark.parametrize("origins", [["*"], ["http://example.org"]])
def test_production_rejects_unsafe_cors(origins):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", api_token="a" * 32, cors_origins=origins)


@pytest.mark.parametrize(
    "url", ["http://remote.invalid", "https://u:p@api.invalid", "https://api.invalid/?key=x"]
)
def test_client_rejects_unsafe_url(url):
    with pytest.raises(ValidationError):
        UISettings(_env_file=None, backend_url=url)


@pytest.mark.parametrize("timeout", [0, -1, 61])
def test_timeout_bounded(timeout):
    with pytest.raises(ValidationError):
        UISettings(_env_file=None, request_timeout_seconds=timeout)
