"""Vendor specific Redfish helpers for manipulating iDRAC accounts.

Example:
    dell = DellIdracClient("10.0.0.5", "root", "pass")
    dell.create_user("monitor", "strong-pass", slot=4)

    sm = SupermicroIdracClient("10.0.0.6", "admin", "pass")
    sm.create_user("monitor", "strong-pass")

    hw = HuaweiIdracClient("10.0.0.7", "admin", "pass")
    hw.create_user("monitor", "strong-pass")
"""

import json
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

import requests


__all__ = [
    "IdracError",
    "BaseRedfishIdracClient",
    "DellIdracClient",
    "SupermicroIdracClient",
    "HuaweiIdracClient",
]


class IdracError(RuntimeError):
    """Raised when a Redfish/iDRAC operation fails."""


class BaseRedfishIdracClient(ABC):
    """Shared Redfish helpers for vendor specific iDRAC clients."""

    def __init__(
        self,
        host: str,
        auth_user: str,
        auth_password: str,
        *,
        proxy: Optional[str] = None,
        verify: bool = False,
        timeout: int = 30,
        dry_run: bool = False,
        session: Optional[requests.Session] = None,
        logger: Optional[Any] = None,
    ) -> None:
        self.host = host.rstrip("/")
        self.auth_user = auth_user
        self.auth_password = auth_password
        self.verify = verify
        self.timeout = timeout
        self.dry_run = dry_run
        self.logger = logger
        self.session = session or requests.Session()
        self.session.verify = verify
        if proxy:
            self.session.proxies.update({"http": proxy, "https": proxy})

    def set_dry_run(self, dry_run: bool) -> None:
        self.dry_run = dry_run

    def create_user(
        self,
        username: str,
        password: str,
        *,
        role: Optional[str] = None,
        enabled: bool = True,
        slot: Optional[int] = None,
    ) -> Dict[str, Any]:
        role_id = role or self._default_role()
        payload = self._build_create_payload(username, password, role_id, enabled)
        method = self._account_create_method()
        url = self._account_create_url(slot)
        return self._request(method, url, payload)

    def update_user(
        self,
        slot: int,
        *,
        username: Optional[str] = None,
        password: Optional[str] = None,
        role: Optional[str] = None,
        enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if slot is None:
            raise ValueError("slot must be set when updating an account")
        payload = self._build_update_payload(username, password, role, enabled)
        method = self._account_update_method()
        url = self._account_update_url(slot)
        return self._request(method, url, payload)

    def _build_create_payload(
        self, username: str, password: str, role: str, enabled: bool
    ) -> Dict[str, Any]:
        return {
            "UserName": username,
            "Password": password,
            "RoleId": role,
            "Enabled": enabled,
        }

    def _build_update_payload(
        self,
        username: Optional[str],
        password: Optional[str],
        role: Optional[str],
        enabled: Optional[bool],
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {}
        if username is not None:
            payload["UserName"] = username
        if password is not None:
            payload["Password"] = password
        if role is not None:
            payload["RoleId"] = role
        if enabled is not None:
            payload["Enabled"] = enabled
        if not payload:
            raise ValueError("At least one field must be provided to update_user")
        return payload

    def _default_role(self) -> str:
        return "ReadOnly"

    def _headers(self) -> Dict[str, str]:
        return {"Content-Type": "application/json"}

    def _auth(self) -> Optional[Any]:
        return (self.auth_user, self.auth_password)

    def _base_url(self) -> str:
        if self.host.startswith("http://") or self.host.startswith("https://"):
            return self.host
        return f"https://{self.host}"

    def _request(self, method: str, url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        self._log(
            f"{method} {url} payload={json.dumps(payload, sort_keys=True)}"
        )
        if self.dry_run:
            return {"dry_run": True, "method": method, "url": url, "payload": payload}
        try:
            response = self.session.request(
                method=method,
                url=url,
                json=payload,
                headers=self._headers(),
                auth=self._auth(),
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise IdracError(f"Request to {url} failed: {exc}") from exc
        if response.status_code >= 400:
            raise IdracError(
                f"{method} {url} failed with status {response.status_code}: {response.text}"
            )
        if not response.content:
            return {}
        try:
            return response.json()
        except ValueError:
            return {"raw": response.text}

    def _log(self, message: str) -> None:
        if self.logger:
            self.logger.debug(message)

    @abstractmethod
    def _account_create_method(self) -> str:
        """Return HTTP method to use when creating accounts."""

    @abstractmethod
    def _account_create_url(self, slot: Optional[int]) -> str:
        """Return URL for account creation."""

    @abstractmethod
    def _account_update_url(self, slot: int) -> str:
        """Return URL for updates."""

    def _account_update_method(self) -> str:
        return "PATCH"


class DellIdracClient(BaseRedfishIdracClient):
    """Implements Dell specific account management."""

    def _account_create_method(self) -> str:
        return "PATCH"

    def _account_create_url(self, slot: Optional[int]) -> str:
        if slot is None:
            raise ValueError("Dell iDRAC requires a slot when creating users")
        return self._slot_url(slot)

    def _account_update_url(self, slot: int) -> str:
        return self._slot_url(slot)

    def _slot_url(self, slot: int) -> str:
        return f"{self._base_url()}/redfish/v1/Managers/iDRAC.Embedded.1/Accounts/{slot}"


class SupermicroIdracClient(BaseRedfishIdracClient):
    """Implements Supermicro specific account management."""

    def _account_create_method(self) -> str:
        return "POST"

    def _account_create_url(self, slot: Optional[int]) -> str:
        return f"{self._base_url()}/redfish/v1/AccountService/Accounts"

    def _account_update_url(self, slot: int) -> str:
        return f"{self._base_url()}/redfish/v1/AccountService/Accounts/{slot}"


class HuaweiIdracClient(SupermicroIdracClient):
    """Supermicro-style workflow with Huawei default role."""

    def _default_role(self) -> str:
        return "Commonuser"
