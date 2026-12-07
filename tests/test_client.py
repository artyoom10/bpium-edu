import httpx
import pytest

from bpium_edu.core.config import UISettings
from bpium_edu.ui.client import APIClient, BackendUnavailable


@pytest.mark.parametrize(
    "status,body", [(500, {}), (401, {}), (200, {"unexpected": True}), (302, {})]
)
def test_client_handles_bad_responses_without_leaking(status, body):
    transport = httpx.MockTransport(lambda request: httpx.Response(status, json=body))
    with pytest.raises(BackendUnavailable) as exc:
        APIClient(UISettings(_env_file=None, api_token="private-test-value"), transport).status()
    assert "private-test-value" not in str(exc.value)


def test_client_timeout():
    def timeout(request):
        raise httpx.ReadTimeout("sensitive upstream message", request=request)

    with pytest.raises(BackendUnavailable) as exc:
        APIClient(UISettings(_env_file=None), httpx.MockTransport(timeout)).status()
    assert "sensitive" not in str(exc.value)


@pytest.mark.integration
def test_real_http(live_api):
    result = APIClient(UISettings(_env_file=None, backend_url=live_api, api_token="")).status()
    assert result.api == "available"
    assert not result.learning_available
    assert httpx.get(f"{live_api}/docs").status_code == 200
