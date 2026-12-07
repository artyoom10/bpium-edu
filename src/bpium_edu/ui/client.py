import httpx
from pydantic import ValidationError

from bpium_edu.core.config import UISettings
from bpium_edu.schemas.health import SystemStatus


class BackendUnavailable(Exception):
    """Safe user-facing error; does not include URL, token or response body."""


class APIClient:
    def __init__(self, settings: UISettings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    def status(self) -> SystemStatus:
        headers = {}
        if self.settings.api_token:
            headers["X-API-Key"] = self.settings.api_token.get_secret_value()
        try:
            with httpx.Client(
                base_url=str(self.settings.backend_url).rstrip("/") + "/",
                timeout=self.settings.request_timeout_seconds,
                headers=headers,
                transport=self.transport,
                follow_redirects=False,
            ) as client:
                response = client.get("api/v1/status")
                response.raise_for_status()
                return SystemStatus.model_validate(response.json())
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {401, 403}:
                raise BackendUnavailable(
                    "API отклонил доступ. Проверьте настройку ключа."
                ) from None
            raise BackendUnavailable(
                "Сервер временно недоступен. Повторите проверку позже."
            ) from None
        except (httpx.RequestError, ValueError, ValidationError):
            raise BackendUnavailable(
                "Нет ответа от API или ответ некорректен. Сервер может запускаться после сна."
            ) from None
