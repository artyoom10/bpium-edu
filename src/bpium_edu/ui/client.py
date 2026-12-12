from typing import Any

import httpx
from pydantic import TypeAdapter

from bpium_edu.core.config import UISettings
from bpium_edu.schemas.health import SystemStatus


class BackendUnavailable(Exception):
    """Sanitized API error; no URL, credentials or upstream response body."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class APIClient:
    def __init__(self, settings: UISettings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    def request(
        self,
        method: str,
        path: str,
        expected: Any = None,
        *,
        token: str | None = None,
        payload: dict | None = None,
    ):
        headers = {}
        if self.settings.api_token:
            headers["X-API-Key"] = self.settings.api_token.get_secret_value()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            with httpx.Client(
                base_url=str(self.settings.backend_url).rstrip("/") + "/api/v1/",
                timeout=self.settings.request_timeout_seconds,
                headers=headers,
                transport=self.transport,
                follow_redirects=False,
            ) as client:
                response = client.request(method, path, json=payload)
                response.raise_for_status()
                if response.status_code == 204:
                    return None
                data = response.json()
                return TypeAdapter(expected).validate_python(data) if expected is not None else data
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            message = {
                401: "Вход отклонён или сессия истекла. Войдите снова или проверьте ключ API.",
                403: "Недостаточно прав для этого действия.",
                404: "Материал недоступен или снят с публикации.",
                409: "Запись уже существует или изменилась. Обновите список и проверьте данные.",
                413: "Слишком большой запрос. Сократите текст.",
                422: "Проверьте заполнение полей и выбранный ответ.",
                429: "Слишком много попыток. Подождите минуту.",
            }.get(code, "Сервер временно недоступен. Повторите проверку позже.")
            raise BackendUnavailable(message, code) from None
        except (httpx.RequestError, ValueError):
            raise BackendUnavailable(
                "Нет ответа от API или ответ некорректен. Сервер может запускаться после сна."
            ) from None

    def status(self) -> SystemStatus:
        return self.request("GET", "status", SystemStatus)
