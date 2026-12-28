"""HenrikDev Valorant API client (stdlib urllib only)."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict


BASE_URL = "https://api.henrikdev.xyz"


class HenrikAPIError(Exception):
    def __init__(self, message: str, status_code: int = 0):
        super().__init__(message)
        self.status_code = status_code


class HenrikClient:
    def __init__(self, api_key: str, timeout: float = 15.0):
        self.api_key = (api_key or "").strip()
        self.timeout = timeout

    def _get(self, path: str) -> Dict[str, Any]:
        if not self.api_key:
            raise HenrikAPIError(
                "Не указан API-ключ HenrikDev. Добавьте бесплатный ключ на вкладке «Настройки».",
                status_code=401,
            )
        url = f"{BASE_URL}{path}"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": self.api_key,
                "Accept": "application/json",
                "User-Agent": "ValorantTrackerPro/1.0",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            code = int(e.code)
            if code in (401, 403):
                raise HenrikAPIError(
                    "Неверный или неактивный API-ключ HenrikDev (HTTP 401/403). Проверьте ключ на вкладке «Настройки».",
                    status_code=code,
                )
            if code == 404:
                raise HenrikAPIError(
                    "Игрок с таким RiotID#TAG не найден в выбранном регионе (HTTP 404). Проверьте имя, тег и регион.",
                    status_code=code,
                )
            if code == 429:
                raise HenrikAPIError(
                    "Превышен лимит запросов HenrikDev API (HTTP 429). Подождите минуту и попробуйте снова.",
                    status_code=code,
                )
            raise HenrikAPIError(
                f"Ошибка сервера HenrikDev API (HTTP {code}). Попробуйте повторить чуть позже.",
                status_code=code,
            )
        except urllib.error.URLError:
            raise HenrikAPIError(
                "Нет связи с сервером HenrikDev API. Проверьте подключение к интернету.",
                status_code=0,
            )
        except TimeoutError:
            raise HenrikAPIError(
                "Истекло время ожидания ответа от HenrikDev API. Попробуйте снова.",
                status_code=0,
            )
        except json.JSONDecodeError:
            raise HenrikAPIError(
                "HenrikDev API вернул некорректный формат ответа.",
                status_code=502,
            )

    def get_account(self, name: str, tag: str) -> Dict[str, Any]:
        q_name = urllib.parse.quote(name.strip(), safe="")
        q_tag = urllib.parse.quote(tag.strip(), safe="")
        return self._get(f"/valorant/v1/account/{q_name}/{q_tag}")

    def get_mmr(self, region: str, name: str, tag: str) -> Dict[str, Any]:
        q_reg = urllib.parse.quote(region.strip().lower(), safe="")
        q_name = urllib.parse.quote(name.strip(), safe="")
        q_tag = urllib.parse.quote(tag.strip(), safe="")
        return self._get(f"/valorant/v2/mmr/{q_reg}/{q_name}/{q_tag}")

    def get_mmr_history(self, region: str, name: str, tag: str) -> Dict[str, Any]:
        q_reg = urllib.parse.quote(region.strip().lower(), safe="")
        q_name = urllib.parse.quote(name.strip(), safe="")
        q_tag = urllib.parse.quote(tag.strip(), safe="")
        return self._get(f"/valorant/v1/mmr-history/{q_reg}/{q_name}/{q_tag}")

    def get_matches(self, region: str, name: str, tag: str, size: int = 10) -> Dict[str, Any]:
        q_reg = urllib.parse.quote(region.strip().lower(), safe="")
        q_name = urllib.parse.quote(name.strip(), safe="")
        q_tag = urllib.parse.quote(tag.strip(), safe="")
        return self._get(f"/valorant/v3/matches/{q_reg}/{q_name}/{q_tag}?size={int(size)}")
