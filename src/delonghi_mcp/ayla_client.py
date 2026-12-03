"""Async client for the Ayla Networks IoT cloud API."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from delonghi_mcp.config import (
    AuthCredentials,
    AylaSettings,
    GigyaCredentials,
    SsoCredentials,
)
from delonghi_mcp.exceptions import (
    AuthenticationError,
    AylaAPIError,
    DeviceNotFoundError,
    NotAuthenticatedError,
    PropertyNotFoundError,
)
from delonghi_mcp.models import AuthState, DeviceInfo, DeviceProperty

logger = logging.getLogger(__name__)

GIGYA_API_KEY = "3_e5qn7USZK-QtsIso1wCelqUKAK_IVEsYshRIssQ-X-k55haiZXmKWDHDRul2e5Y2"
GIGYA_BASE_URL = "https://accounts.eu1.gigya.com"
DEFAULT_TOKEN_TTL_SECONDS = 86400


class AylaClient:
    def __init__(
        self,
        http_client: httpx.AsyncClient,
        settings: AylaSettings,
        token_file: Path | None = None,
    ):
        self._http = http_client
        self._settings = settings
        self._auth: AuthState | None = None
        self._devices: list[DeviceInfo] = []
        self._token_file = token_file if token_file is not None else settings.token_file

    @property
    def is_authenticated(self) -> bool:
        return self._auth is not None

    def _save_refresh_token(self, refresh_token: str) -> None:
        tmp_path: Path | None = None
        try:
            self._token_file.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                dir=self._token_file.parent,
                prefix=".ayla_token.",
                suffix=".tmp",
                delete=False,
                encoding="utf-8",
            ) as tmp:
                tmp_path = Path(tmp.name)
                os.chmod(tmp_path, 0o600)
                json.dump({"refresh_token": refresh_token}, tmp)
            os.replace(tmp_path, self._token_file)
        except OSError:
            logger.debug("Could not persist refresh token to %s", self._token_file, exc_info=True)
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def _clear_refresh_token(self) -> None:
        try:
            self._token_file.unlink(missing_ok=True)
        except OSError:
            logger.debug("Could not remove stale token file %s", self._token_file, exc_info=True)

    def _load_refresh_token(self) -> str | None:
        try:
            data = json.loads(self._token_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        token = data.get("refresh_token")
        return token if isinstance(token, str) and token else None

    @staticmethod
    def _parse_json(resp: httpx.Response, context: str) -> Any:
        try:
            return resp.json()
        except ValueError as e:
            raise AylaAPIError(f"{context} returned invalid JSON.") from e

    @staticmethod
    def _raise_for_status(resp: httpx.Response, context: str) -> None:
        if resp.status_code >= 400:
            raise AylaAPIError(
                f"{context} failed with HTTP {resp.status_code}: {resp.text}"
            )

    async def _send(self, method: str, url: str, context: str, **kwargs: Any) -> httpx.Response:
        try:
            return await self._http.request(method, url, **kwargs)
        except httpx.HTTPError as e:
            raise AylaAPIError(f"{context} request failed: {e}") from e

    def _parse_auth_response(
        self, data: Any, fallback_role: str = ""
    ) -> AuthState:
        if not isinstance(data, dict):
            raise AuthenticationError("Unexpected authentication response format from Ayla.")
        access_token = data.get("access_token")
        refresh_token = data.get("refresh_token")
        if not isinstance(access_token, str) or not access_token:
            raise AuthenticationError("Ayla authentication response missing access_token.")
        if not isinstance(refresh_token, str) or not refresh_token:
            raise AuthenticationError("Ayla authentication response missing refresh_token.")

        raw_ttl = data.get("expires_in", DEFAULT_TOKEN_TTL_SECONDS)
        ttl_seconds = (
            raw_ttl
            if isinstance(raw_ttl, (int, float)) and not isinstance(raw_ttl, bool) and raw_ttl > 0
            else DEFAULT_TOKEN_TTL_SECONDS
        )
        role = data.get("role", fallback_role)
        auth = AuthState(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=datetime.now(UTC) + timedelta(seconds=ttl_seconds),
            role=role if isinstance(role, str) else fallback_role,
        )
        self._auth = auth
        self._save_refresh_token(auth.refresh_token)
        return auth

    async def _authenticate_with_credentials(self, creds: AuthCredentials) -> AuthState:
        match creds:
            case GigyaCredentials(email=email, password=password):
                return await self._authenticate_gigya(email, password)
            case SsoCredentials(token=token):
                return await self._authenticate_sso(token, via_gigya=False)

    async def authenticate(self) -> AuthState:
        """Authenticate with Ayla IoT cloud.

        Tries in order: persisted refresh token, then configured credentials
        (email/password via Gigya or raw SSO token).
        """
        saved_token = self._load_refresh_token()
        if saved_token:
            try:
                return await self._refresh_with_token(saved_token)
            except AuthenticationError:
                pass

        creds = self._settings.credentials
        if creds is not None:
            return await self._authenticate_with_credentials(creds)

        raise AuthenticationError(
            "No credentials configured and no saved refresh token. "
            "Set DELONGHI_EMAIL + DELONGHI_PASSWORD, or DELONGHI_AYLA_SSO_TOKEN in .env."
        )

    async def _authenticate_gigya(self, email: str, password: str) -> AuthState:
        resp = await self._send(
            "POST",
            f"{GIGYA_BASE_URL}/accounts.login",
            "Gigya login",
            data={
                "apiKey": GIGYA_API_KEY,
                "loginID": email,
                "password": password,
                "sessionExpiration": 7776000,
                "targetEnv": "mobile",
                "include": "profile,id_token,data,preferences",
                "httpStatusCodes": "true",
            },
        )
        if resp.status_code != 200:
            raise AuthenticationError(
                f"Gigya login failed with status {resp.status_code}: {resp.text}"
            )
        login_data = self._parse_json(resp, "Gigya login")
        if not isinstance(login_data, dict):
            raise AuthenticationError("Gigya login returned unexpected response format.")
        if login_data.get("errorCode", 0) != 0:
            msg = login_data.get(
                "errorDetails", login_data.get("errorMessage", "Unknown error")
            )
            raise AuthenticationError(f"Gigya login failed: {msg}")

        id_token = login_data.get("id_token")
        if not isinstance(id_token, str) or not id_token:
            raise AuthenticationError("Gigya login response missing id_token.")

        return await self._authenticate_sso(id_token, via_gigya=True)

    async def _authenticate_sso(self, token: str, *, via_gigya: bool = False) -> AuthState:
        url = f"{self._settings.ayla_auth_base_url}/api/v1/token_sign_in"
        payload = {
            "app_id": self._settings.ayla_app_id,
            "app_secret": self._settings.ayla_app_secret,
            "token": token,
        }

        resp = await self._send("POST", url, "Ayla token sign-in", json=payload)
        if resp.status_code in (401, 403):
            if via_gigya:
                raise AuthenticationError(
                    "Ayla rejected the Gigya JWT token. Verify account credentials and retry."
                )
            raise AuthenticationError(
                "SSO token rejected. The token may have expired — "
                "re-open the Coffee Link app with the MITM proxy to capture a fresh one."
            )
        if resp.status_code == 404:
            raise AuthenticationError(
                "Invalid app_id or app_secret. "
                "See docs/reverse-engineering-guide.md to obtain correct values."
            )
        if resp.status_code != 200:
            raise AuthenticationError(
                f"SSO authentication failed with status {resp.status_code}: {resp.text}"
            )
        return self._parse_auth_response(self._parse_json(resp, "Ayla token sign-in"))

    async def _refresh_with_token(
        self, refresh_token: str, *, fallback_role: str = ""
    ) -> AuthState:
        url = f"{self._settings.ayla_auth_base_url}/users/refresh_token.json"
        payload = {"user": {"refresh_token": refresh_token}}

        resp = await self._send("POST", url, "Ayla token refresh", json=payload)
        if resp.status_code != 200:
            self._auth = None
            self._clear_refresh_token()
            raise AuthenticationError("Token refresh failed. Please re-authenticate.")

        return self._parse_auth_response(
            self._parse_json(resp, "Ayla token refresh"),
            fallback_role=fallback_role,
        )

    async def refresh_token(self) -> AuthState:
        if not self._auth:
            raise NotAuthenticatedError("No active session to refresh.")
        return await self._refresh_with_token(
            self._auth.refresh_token, fallback_role=self._auth.role
        )

    async def _refresh_or_reauthenticate(self, auth: AuthState) -> AuthState:
        try:
            return await self._refresh_with_token(
                auth.refresh_token, fallback_role=auth.role
            )
        except AuthenticationError:
            creds = self._settings.credentials
            if creds is not None:
                return await self._authenticate_with_credentials(creds)
            raise

    async def _ensure_auth(self) -> AuthState:
        if self._auth is None:
            saved_token = self._load_refresh_token()
            creds = self._settings.credentials
            if saved_token is not None:
                try:
                    return await self._refresh_with_token(saved_token)
                except AuthenticationError:
                    if creds is None:
                        raise
            if creds is None:
                raise NotAuthenticatedError(
                    "Not authenticated and no credentials configured."
                )
            return await self._authenticate_with_credentials(creds)

        if self._auth.expires_at - datetime.now(UTC) < timedelta(seconds=60):
            return await self._refresh_or_reauthenticate(self._auth)

        return self._auth

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        auth = await self._ensure_auth()
        url = f"{self._settings.ayla_ads_base_url}{path}"
        headers = {"Authorization": f"auth_token {auth.access_token}"}

        resp = await self._send(method, url, f"{method} {path}", headers=headers, **kwargs)

        if resp.status_code == 401:
            auth = await self._refresh_or_reauthenticate(auth)
            headers["Authorization"] = f"auth_token {auth.access_token}"
            resp = await self._send(
                method, url, f"{method} {path}", headers=headers, **kwargs
            )

        return resp

    async def list_devices(self) -> list[DeviceInfo]:
        resp = await self._request("GET", "/apiv1/devices.json")
        self._raise_for_status(resp, "List devices")
        raw = self._parse_json(resp, "List devices")
        if not isinstance(raw, list):
            raise AylaAPIError("List devices returned unexpected payload.")

        devices: list[DeviceInfo] = []
        for item in raw:
            if not isinstance(item, dict):
                raise AylaAPIError("Device entry has unexpected format.")
            d = item.get("device", item)
            if not isinstance(d, dict) or not isinstance(d.get("dsn"), str):
                raise AylaAPIError("Device entry missing required 'dsn' field.")
            devices.append(
                DeviceInfo(
                    dsn=d["dsn"],
                    device_id=d.get("id", 0),
                    product_name=d.get("product_name", ""),
                    model=d.get("model", ""),
                    oem_model=d.get("oem_model", ""),
                    mac=d.get("mac"),
                    lan_ip=d.get("lan_ip"),
                    connection_status=d.get("connection_status", "unknown"),
                    connected_at=d.get("connected_at"),
                )
            )

        self._devices = devices
        return devices

    def _resolve_dsn(self, dsn: str | None) -> str:
        if dsn:
            return dsn
        if len(self._devices) == 1:
            return self._devices[0].dsn
        if not self._devices:
            raise DeviceNotFoundError("No devices cached. Call 'list_devices' first.")
        raise DeviceNotFoundError(
            f"Multiple devices found ({len(self._devices)}). "
            "Specify a DSN. Available: " + ", ".join(d.dsn for d in self._devices)
        )

    @staticmethod
    def _parse_property(p: Any) -> DeviceProperty:
        if not isinstance(p, dict) or not isinstance(p.get("name"), str):
            raise AylaAPIError("Property entry missing required 'name' field.")
        direction = p.get("direction", "")
        return DeviceProperty(
            name=p["name"],
            value=p.get("value"),
            read_only=direction == "output",
            type=p.get("base_type", "string"),
            direction=direction,
            updated_at=p.get("data_updated_at"),
        )

    async def get_device_properties(
        self, dsn: str | None = None
    ) -> list[DeviceProperty]:
        dsn = self._resolve_dsn(dsn)
        resp = await self._request("GET", f"/apiv1/dsns/{dsn}/properties.json")
        self._raise_for_status(resp, f"Get properties for {dsn}")
        raw = self._parse_json(resp, f"Get properties for {dsn}")
        if not isinstance(raw, list):
            raise AylaAPIError(f"Get properties for {dsn} returned unexpected payload.")
        return [
            self._parse_property(
                item.get("property", item) if isinstance(item, dict) else item
            )
            for item in raw
        ]

    async def get_property(
        self, property_name: str, dsn: str | None = None
    ) -> DeviceProperty:
        dsn = self._resolve_dsn(dsn)
        resp = await self._request(
            "GET", f"/apiv1/dsns/{dsn}/properties/{property_name}.json"
        )
        if resp.status_code == 404:
            raise PropertyNotFoundError(
                f"Property '{property_name}' not found on device {dsn}."
            )
        self._raise_for_status(resp, f"Get property '{property_name}'")

        data = self._parse_json(resp, f"Get property '{property_name}'")
        payload = data.get("property", data) if isinstance(data, dict) else data
        return self._parse_property(payload)

    async def set_property(
        self, property_name: str, value: Any, dsn: str | None = None
    ) -> dict[str, Any]:
        dsn = self._resolve_dsn(dsn)
        resp = await self._request(
            "POST",
            f"/apiv1/dsns/{dsn}/properties/{property_name}/datapoints.json",
            json={"datapoint": {"value": value}},
        )
        if resp.status_code == 404:
            raise PropertyNotFoundError(
                f"Property '{property_name}' not found on device {dsn}."
            )
        self._raise_for_status(resp, f"Set property '{property_name}'")
        data = self._parse_json(resp, f"Set property '{property_name}'")
        if not isinstance(data, dict):
            raise AylaAPIError(f"Set property '{property_name}' returned unexpected payload.")
        return data
