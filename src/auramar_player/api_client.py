"""HTTP client for the Auramar API contract v1.

Implements every endpoint documented in docs/api-contract-player-server.md.
Raises typed exceptions on error so callers can branch on code without parsing
HTTP status numbers.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field
from typing import Any

import httpx

from auramar_player.utils.logging import get_logger

logger = get_logger("auramar.api_client")

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class APIError(Exception):
    """Base class for all API errors."""

    def __init__(self, status: int, code: str, message: str, request_id: str = "") -> None:
        super().__init__(f"[{status}] {code}: {message}")
        self.status = status
        self.code = code
        self.message = message
        self.request_id = request_id


class AuthError(APIError):
    """401 / 403 — invalid or forbidden token."""


class NotFoundError(APIError):
    """404 — resource does not exist."""


class ConflictError(APIError):
    """409 — state conflict (e.g. provisioning_code already used, schedule not ready yet)."""


class RateLimitError(APIError):
    """429 — too many requests.  retry_after carries the Retry-After value in seconds."""

    def __init__(self, *args: Any, retry_after: int = 60, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.retry_after = retry_after


class ServerError(APIError):
    """5xx — server-side failure, safe to retry with backoff."""


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


@dataclass
class ScheduleItem:
    ad_order_id: str
    asset_id: str
    weight: float


@dataclass
class ScheduleResponse:
    player_id: str
    date: str
    generated_at: str
    policy: str
    items: list[ScheduleItem]


@dataclass
class AssetDistributionItem:
    asset_id: str
    media_type: str
    mime_type: str
    file_url: str
    file_url_expires_at: str
    file_size_bytes: int
    checksum_sha256: str
    duration_seconds: float
    width_px: int | None
    height_px: int | None
    expected_state: str


@dataclass
class AssetDistributionsResponse:
    player_id: str
    as_of: str
    items: list[AssetDistributionItem]
    to_remove: list[str]


@dataclass
class HeartbeatPayload:
    reported_at: str
    software_version: str
    cpu_pct: float | None = None
    mem_pct: float | None = None
    disk_pct: float | None = None
    temperature_c: float | None = None
    network_quality: str | None = None
    last_played_asset_id: str | None = None
    current_schedule_date: str | None = None
    buffered_events_count: int = 0
    payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "reported_at": self.reported_at,
            "software_version": self.software_version,
            "buffered_events_count": self.buffered_events_count,
        }
        for attr in (
            "cpu_pct",
            "mem_pct",
            "disk_pct",
            "temperature_c",
            "network_quality",
            "last_played_asset_id",
            "current_schedule_date",
        ):
            v = getattr(self, attr)
            if v is not None:
                d[attr] = v
        if self.payload:
            d["payload"] = self.payload
        return d


@dataclass
class Command:
    id: str
    kind: str
    issued_at: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class HeartbeatResponse:
    received_at: str
    next_heartbeat_in_seconds: int
    commands: list[Command]


@dataclass
class PlaybackEvent:
    client_event_id: str
    asset_id: str
    started_at: str
    ended_at: str
    duration_played_seconds: float
    completed: bool
    ad_order_id: str | None = None
    payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "client_event_id": self.client_event_id,
            "asset_id": self.asset_id,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_played_seconds": self.duration_played_seconds,
            "completed": self.completed,
        }
        if self.ad_order_id is not None:
            d["ad_order_id"] = self.ad_order_id
        if self.payload:
            d["payload"] = self.payload
        return d


@dataclass
class PlaybackEventsResponse:
    accepted: int
    duplicates: list[str]
    rejected: list[dict[str, str]]


@dataclass
class ProvisionResponse:
    api_key: str
    player_id: str
    building_id: str
    elevator_label: str
    timezone: str


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class AuramarAPIClient:
    """Async HTTP client for the Auramar player API.

    Usage:
        async with AuramarAPIClient(base_url, player_id, version) as client:
            client.set_api_key(key)
            schedule = await client.get_schedule()
    """

    def __init__(self, base_url: str, player_id: str, software_version: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._player_id = player_id
        self._software_version = software_version
        self._api_key: str = ""
        self._http: httpx.AsyncClient | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def __aenter__(self) -> AuramarAPIClient:
        self._http = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=5.0),
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._http:
            await self._http.aclose()
            self._http = None

    def set_api_key(self, api_key: str) -> None:
        self._api_key = api_key

    @property
    def _user_agent(self) -> str:
        return f"Auramar-Player/{self._software_version} (player={self._player_id})"

    @property
    def _player_url(self) -> str:
        return f"{self._base_url}/players/{self._player_id}"

    # ------------------------------------------------------------------
    # Internal request helper
    # ------------------------------------------------------------------

    async def _request(
        self,
        method: str,
        url: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        authenticated: bool = True,
    ) -> dict[str, Any] | None:
        if self._http is None:
            raise RuntimeError("Client not started — use as async context manager")
        if authenticated and not self._api_key:
            raise AuthError(401, "no_api_key", "api_key not set — provision first")

        headers: dict[str, str] = {"User-Agent": self._user_agent}
        if authenticated:
            headers["Authorization"] = f"Bearer {self._api_key}"

        logger.debug("api request", method=method, url=url)
        response = await self._http.request(
            method, url, json=json, params=params, headers=headers
        )

        request_id = response.headers.get("X-Request-Id", "")
        logger.debug(
            "api response",
            status=response.status_code,
            url=url,
            request_id=request_id,
        )

        if response.status_code in (200, 201, 202):
            return response.json()  # type: ignore[no-any-return]
        if response.status_code == 204:
            return None

        # Error path — parse the error body if possible
        error_body: dict[str, Any] = {}
        with contextlib.suppress(Exception):
            error_body = response.json()

        err = error_body.get("error", {})
        code = str(err.get("code", "unknown"))
        message = str(err.get("message", response.text))
        req_id = str(error_body.get("request_id", request_id))

        if response.status_code in (401, 403):
            raise AuthError(response.status_code, code, message, req_id)
        if response.status_code == 404:
            raise NotFoundError(response.status_code, code, message, req_id)
        if response.status_code == 409:
            raise ConflictError(response.status_code, code, message, req_id)
        if response.status_code == 429:
            retry_after = int(response.headers.get("Retry-After", "60"))
            raise RateLimitError(
                response.status_code, code, message, req_id, retry_after=retry_after
            )
        if response.status_code >= 500:
            raise ServerError(response.status_code, code, message, req_id)

        raise APIError(response.status_code, code, message, req_id)

    # ------------------------------------------------------------------
    # Endpoint 1: POST /auth/provision
    # ------------------------------------------------------------------

    async def provision(
        self,
        provisioning_code: str,
        *,
        mac_address: str | None = None,
        hardware_version: str | None = None,
    ) -> ProvisionResponse:
        """Exchange a provisioning_code for an api_key (first boot only)."""
        device_info: dict[str, Any] = {"software_version": self._software_version}
        if mac_address:
            device_info["mac_address"] = mac_address
        if hardware_version:
            device_info["hardware_version"] = hardware_version

        body = await self._request(
            "POST",
            f"{self._base_url}/auth/provision",
            json={
                "player_id": self._player_id,
                "provisioning_code": provisioning_code,
                "device_info": device_info,
            },
            authenticated=False,
        )
        assert body is not None
        p = body["player"]
        return ProvisionResponse(
            api_key=str(body["api_key"]),
            player_id=str(p["id"]),
            building_id=str(p["building_id"]),
            elevator_label=str(p["elevator_label"]),
            timezone=str(p["timezone"]),
        )

    # ------------------------------------------------------------------
    # Endpoint 2: GET /players/{id}/schedule
    # ------------------------------------------------------------------

    async def get_schedule(self, date: str | None = None) -> ScheduleResponse:
        params: dict[str, str] = {}
        if date:
            params["date"] = date

        body = await self._request("GET", f"{self._player_url}/schedule", params=params)
        assert body is not None
        return ScheduleResponse(
            player_id=str(body["player_id"]),
            date=str(body["date"]),
            generated_at=str(body["generated_at"]),
            policy=str(body["policy"]),
            items=[
                ScheduleItem(
                    ad_order_id=str(item["ad_order_id"]),
                    asset_id=str(item["asset_id"]),
                    weight=float(item["weight"]),
                )
                for item in body.get("items", [])
            ],
        )

    # ------------------------------------------------------------------
    # Endpoint 3: GET /players/{id}/asset-distributions
    # ------------------------------------------------------------------

    async def get_asset_distributions(self) -> AssetDistributionsResponse:
        body = await self._request("GET", f"{self._player_url}/asset-distributions")
        assert body is not None
        return AssetDistributionsResponse(
            player_id=str(body["player_id"]),
            as_of=str(body["as_of"]),
            items=[
                AssetDistributionItem(
                    asset_id=str(it["asset_id"]),
                    media_type=str(it["media_type"]),
                    mime_type=str(it["mime_type"]),
                    file_url=str(it["file_url"]),
                    file_url_expires_at=str(it["file_url_expires_at"]),
                    file_size_bytes=int(it["file_size_bytes"]),
                    checksum_sha256=str(it["checksum_sha256"]),
                    duration_seconds=float(it["duration_seconds"]),
                    width_px=int(it["width_px"]) if it.get("width_px") is not None else None,
                    height_px=int(it["height_px"]) if it.get("height_px") is not None else None,
                    expected_state=str(it["expected_state"]),
                )
                for it in body.get("items", [])
            ],
            to_remove=[str(a) for a in body.get("to_remove", [])],
        )

    # ------------------------------------------------------------------
    # Endpoint 4: POST /players/{id}/asset-distributions/{asset_id}/ack
    # ------------------------------------------------------------------

    async def ack_asset_distribution(
        self,
        asset_id: str,
        state: str,
        *,
        bytes_local: int | None = None,
        downloaded_at: str | None = None,
        checksum_verified: bool = False,
        error_message: str | None = None,
    ) -> None:
        body: dict[str, Any] = {"state": state, "checksum_verified": checksum_verified}
        if bytes_local is not None:
            body["bytes_local"] = bytes_local
        if downloaded_at:
            body["downloaded_at"] = downloaded_at
        if error_message:
            body["error_message"] = error_message

        await self._request(
            "POST",
            f"{self._player_url}/asset-distributions/{asset_id}/ack",
            json=body,
        )

    # ------------------------------------------------------------------
    # Endpoint 5: POST /players/{id}/heartbeat
    # ------------------------------------------------------------------

    async def heartbeat(self, payload: HeartbeatPayload) -> HeartbeatResponse:
        body = await self._request(
            "POST", f"{self._player_url}/heartbeat", json=payload.to_dict()
        )
        assert body is not None
        return HeartbeatResponse(
            received_at=str(body["received_at"]),
            next_heartbeat_in_seconds=int(body.get("next_heartbeat_in_seconds", 60)),
            commands=[
                Command(
                    id=str(cmd["id"]),
                    kind=str(cmd["kind"]),
                    issued_at=str(cmd["issued_at"]),
                    payload=dict(cmd.get("payload") or {}),
                )
                for cmd in body.get("commands", [])
            ],
        )

    # ------------------------------------------------------------------
    # Endpoint 6: POST /players/{id}/commands/{cmd_id}/ack
    # ------------------------------------------------------------------

    async def ack_command(
        self,
        command_id: str,
        result: str,
        *,
        executed_at: str,
        notes: str = "",
        error_message: str = "",
    ) -> None:
        body: dict[str, Any] = {"result": result, "executed_at": executed_at, "notes": notes}
        if error_message:
            body["error_message"] = error_message

        await self._request(
            "POST",
            f"{self._player_url}/commands/{command_id}/ack",
            json=body,
        )

    # ------------------------------------------------------------------
    # Endpoint 7: POST /players/{id}/playback-events
    # ------------------------------------------------------------------

    async def upload_playback_events(
        self, events: list[PlaybackEvent]
    ) -> PlaybackEventsResponse:
        body = await self._request(
            "POST",
            f"{self._player_url}/playback-events",
            json={"events": [e.to_dict() for e in events]},
        )
        assert body is not None
        return PlaybackEventsResponse(
            accepted=int(body.get("accepted", 0)),
            duplicates=[str(d) for d in body.get("duplicates", [])],
            rejected=[dict(r) for r in body.get("rejected", [])],
        )

    # ------------------------------------------------------------------
    # Endpoint 8: POST /players/{id}/rotate-key
    # ------------------------------------------------------------------

    async def rotate_key(self) -> str:
        """Request a new api_key (old key is used to auth this call)."""
        body = await self._request("POST", f"{self._player_url}/rotate-key")
        assert body is not None
        new_key = str(body["api_key"])
        logger.info("api_key rotated")
        return new_key

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def wait_for_rate_limit(self, error: RateLimitError) -> None:
        logger.warning("rate limited", retry_after_s=error.retry_after)
        await asyncio.sleep(error.retry_after)
