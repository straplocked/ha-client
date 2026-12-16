"""API Client for HA Dispatch Server."""
import json
import logging
from typing import Any, Dict, List, Optional
import aiohttp
from datetime import datetime, timezone

from .const import (
    API_ACCESS_EXCHANGE,
    API_ACCESS_FRAMES,
    API_AUTOMATIONS,
    API_AUTOMATIONS_STATUS,
    API_SCREEN_DEVICES,
    API_ACCESS_PENDING,
    API_ACCESS_POLL,
    API_BACKUPS_BATCH,
    API_ACCESS_RESPOND,
    API_ACCESS_REVOKE,
    API_COMPONENTS,
    API_DISCOVERED,
    API_ENHANCED_PERMISSIONS,
    API_ENHANCED_PERMISSIONS_REVOKE,
    API_FLOORPLAN_ENTITIES,
    API_FLOORPLAN_PENDING,
    API_FLOORPLAN_REPORT,
    API_REMOTE_UI,
    API_REMOTE_UI_CSR,
    API_REMOTE_UI_STATUS,
    API_REMOTE_UI_TOKEN,
    API_UPDATES_PENDING,
    API_UPDATES_REPORT,
    ACCESS_POLL_TIMEOUT,
    FLOORPLAN_DOWNLOAD_CHUNK_BYTES,
    FLOORPLAN_MAX_ASSET_BYTES,
    PAIRING_CODE_INVALID_ERROR,
)
from .pairing import normalize_pairing_code

_LOGGER = logging.getLogger(__name__)


class RegistrationSecretError(Exception):
    """Raised when the server rejects the enrolment secret."""


class PairingCodeError(Exception):
    """Raised when the server refuses a pairing code (HTTP 422).

    Wrong, expired or already used -- the server deliberately does not say
    which, and neither can we. The remedy is the same in every case: a new
    code from the installer.
    """


class RegistrationThrottledError(Exception):
    """Raised when the server is rate-limiting registration (HTTP 429).

    Pairing codes are short, so the server throttles guesses. Not a transport
    failure: asking again at once only extends the wait.
    """


def is_invalid_pairing_code_body(body: Any) -> bool:
    """Whether a 422 body is the server's ``{"error": "invalid_pairing_code"}``.

    Accepts the raw text or the parsed JSON. Pure; tested directly. Matched on
    the parsed field rather than a substring, so a validation message that
    merely mentions the field (``"The pairing code field must be ..."``) is
    not mistaken for it.
    """
    if isinstance(body, (str, bytes)):
        try:
            body = json.loads(body)
        except (TypeError, ValueError):
            return False
    return isinstance(body, dict) and body.get("error") == PAIRING_CODE_INVALID_ERROR


class InstallationAuthError(Exception):
    """Raised when the server rejects this installation's bearer token.

    Deliberately not an aiohttp.ClientError: a rejected token is not a
    transient network problem and must not be retried indefinitely. It means
    the server no longer recognises this installation -- its record was removed,
    or the database was rebuilt -- and the only route back is to re-enrol.
    """


class InstallationGoneError(InstallationAuthError):
    """Raised when the server has no installation with our stored id.

    Subclasses InstallationAuthError because the remedy is identical: re-enrol.
    This is the more common case in practice -- Laravel resolves the route model
    before the auth middleware runs, so an installation whose record was removed
    (or a database that was rebuilt, renumbering ids) answers 404 rather than
    401, no matter what token is presented.
    """


class ClientIdTakenError(Exception):
    """Raised when the server already has an installation with this client_id."""


class RemoteAccessUnavailable(Exception):
    """Raised when this server does not offer the remote access endpoints.

    Deliberately NOT an InstallationGoneError, even though both arrive as a
    404. A server predating remote access answers 404 for every /access/ path
    while the installation itself is perfectly healthy, and treating that as
    "the server has forgotten us" would re-enrol a working installation once a
    minute, forever.
    """


class RemoteAccessConflict(Exception):
    """Raised when the server refuses an access decision with a 422.

    A normal outcome, not a failure: the request was already answered on the
    web consent page, or it lapsed while the notification sat on screen. The
    only correct response is to clear the prompt, never to retry.
    """


class RemoteUpdatesUnavailable(Exception):
    """Raised when this server does not offer the remote update endpoints.

    Like RemoteAccessUnavailable, and for the same reason: a server predating
    remote updates answers 404 for every /updates/ path while the installation
    is perfectly healthy, and treating that as "the server has forgotten us"
    would re-enrol a working installation forever.
    """


class BackupReportingUnavailable(Exception):
    """Raised when this server does not accept backup reports.

    Same reasoning as RemoteUpdatesUnavailable: a server predating backup
    verification answers 404 for /backups/batch while the installation is
    perfectly healthy.
    """


class FloorplanUnavailable(Exception):
    """Raised when this server does not offer the floorplan deploy endpoints.

    Like RemoteUpdatesUnavailable and RemoteAccessUnavailable, and for the
    same reason: a server predating this feature answers 404 for every
    /floorplan/ path while the installation itself is perfectly healthy.
    """


class RemoteUiUnavailable(Exception):
    """Raised when this server does not offer the Remote UI endpoints.

    Same reasoning as the other *Unavailable errors, and the same trap: a
    server predating Remote UI answers 404 for every /remote-ui path while the
    installation itself is perfectly healthy. Mapping that onto
    InstallationGoneError would re-enrol a working installation once a minute,
    forever. The provisioner asks once per run and then leaves whatever files
    were placed by hand exactly as they are.
    """


class EnhancedPermissionsUnavailable(Exception):
    """Raised when this server does not offer the enhanced-permissions endpoints.

    The same trap as every other *Unavailable error: a server predating the
    feature answers 404 for both paths while the installation is perfectly
    healthy. Mapping that onto InstallationGoneError would re-enrol a working
    installation once a minute, forever. Asked once per run.
    """


class EntityCatalogUnavailable(Exception):
    """Raised when this server does not take the house's device list.

    Its own error rather than FloorplanUnavailable, although the path is under
    /floorplan/: a server that offers deploys but predates the catalog answers
    404 here, and that must cost the catalog alone, never the deploys. Asked
    once per run.
    """


class DiscoveryUnavailable(Exception):
    """Raised when this server does not take the discovered-devices report.

    The same trap as every other *Unavailable error: a server predating the
    feature answers 404 for /discovered while the installation is perfectly
    healthy. Mapping that onto InstallationGoneError would re-enrol a working
    installation once a minute, forever. Asked once per run.
    """


class AutomationsUnavailable(Exception):
    """Raised when this server does not offer the managed-automations endpoints.

    The same trap as every other *Unavailable error: a server predating the
    feature answers 404 for both /automations paths while the installation is
    perfectly healthy. Mapping that onto InstallationGoneError would re-enrol a
    working installation once a minute, forever. Asked once per run.
    """


class RemoteUiRefused(Exception):
    """Raised when the server declines a Remote UI provisioning step.

    409: the house is not switched on. 422: the CSR does not name the house's
    hostname. 429: a certificate was signed in the last 24 hours. None of
    these is a transport failure and none is fixed by asking again at once,
    so the provisioner backs off rather than retrying every poll.
    """

    def __init__(self, status: int, detail: str = ""):
        super().__init__(f"HTTP {status}: {detail}" if detail else f"HTTP {status}")
        self.status = status
        self.detail = detail


class HADispatchApiClient:
    """HA Dispatch API Client."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        server_url: str,
        token: Optional[str] = None,
    ):
        """Initialize API client."""
        self.session = session
        self.server_url = server_url.rstrip("/")
        self.token = token

    @staticmethod
    async def _raise_for_status(response, *, installation_scoped: bool = True) -> None:
        """Map "server does not recognise us" onto distinct errors.

        installation_scoped is False for registration, where a 404 means the
        server URL or path is wrong rather than the installation being absent.
        """
        if response.status == 401:
            raise InstallationAuthError(
                f"Server rejected the installation token (HTTP 401) for {response.url}"
            )
        if installation_scoped and response.status == 404:
            raise InstallationGoneError(
                f"Server has no record of this installation (HTTP 404) at {response.url}"
            )
        response.raise_for_status()

    def _get_headers(self) -> Dict[str, str]:
        """Get request headers."""
        headers = {
            "Content-Type": "application/json",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    async def register_installation(
        self,
        client_id: str,
        hostname: str,
        name: Optional[str] = None,
        ha_version: Optional[str] = None,
        os_info: Optional[str] = None,
        registration_secret: Optional[str] = None,
        client_version: Optional[str] = None,
        pairing_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Register installation with server.

        Internet-facing servers require an enrolment secret: registration is the
        only unauthenticated endpoint and it issues a bearer token, so without
        one anybody who can reach the URL can mint installations. Servers on a
        trusted network may leave it unset, hence the optional argument.

        A pairing code satisfies that requirement instead, and assigns the new
        installation to the installer who made the code. It is normalised here
        exactly as the server normalises it, so ``abcd-efgh`` and ``ABCDEFGH``
        are the same code. A refused code raises PairingCodeError; a throttled
        attempt raises RegistrationThrottledError.
        """
        url = f"{self.server_url}/api/v1/installations/register"
        data = {
            "client_id": client_id,
            "hostname": hostname,
            "name": name or hostname,
            "ha_version": ha_version,
            "os_info": os_info,
            "client_version": client_version,
        }
        code = normalize_pairing_code(pairing_code)
        if code:
            data["pairing_code"] = code

        headers = self._get_headers()
        if registration_secret:
            headers["X-Registration-Secret"] = registration_secret

        _LOGGER.debug("Registering installation with server: %s", url)
        async with self.session.post(url, json=data, headers=headers) as response:
            if response.status == 401:
                # Distinct from a transport failure: the server is reachable and
                # answering, the secret is simply missing or wrong.
                raise RegistrationSecretError(
                    "Server rejected the registration secret"
                )
            if response.status == 429:
                raise RegistrationThrottledError(
                    "Too many registration attempts; the server asked us to wait"
                )
            if response.status == 422:
                body = await response.text()
                # Checked first: the pairing refusal is a body of its own, and
                # a client_id clash is only ever matched as a substring.
                if is_invalid_pairing_code_body(body):
                    raise PairingCodeError("The server refused the pairing code")
                if "client_id" in body:
                    raise ClientIdTakenError(body)
            await self._raise_for_status(response, installation_scoped=False)
            result = await response.json()
            _LOGGER.info("Successfully registered installation: %s", result.get("installation_id"))
            return result

    async def report_status(
        self,
        installation_id: str,
        ha_version: Optional[str] = None,
        os_info: Optional[str] = None,
        client_version: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Report installation status.

        client_version lets the server see which client build is actually
        running. It is also how an update is confirmed independently of the
        client's own success report -- a version that changes on the next
        heartbeat is proof the swap took, whatever the client claimed.
        """
        url = f"{self.server_url}/api/v1/installations/{installation_id}/status"
        data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "ha_version": ha_version,
            "os_info": os_info,
            "client_version": client_version,
        }

        _LOGGER.debug("Reporting status to server")
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_status(response)
            return await response.json()

    async def report_client_update(
        self,
        installation_id: str,
        status: str,
        from_version: Optional[str] = None,
        to_version: Optional[str] = None,
        phase: Optional[str] = None,
        error: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Report the outcome of a client self-update.

        Args:
            installation_id: Installation ID
            status: started, success, or failed
            from_version: Version running before the update
            to_version: Version being installed
            phase: Which step failed (download, verify, validate, swap, ...)
            error: Failure detail, omitted on success

        An installation that reports "started" and is never heard from again is
        the signal that halts a fleet rollout, so this is called before the
        swap as well as after it.
        """
        url = (
            f"{self.server_url}/api/v1/installations/{installation_id}/client-update"
        )
        data = {
            "status": status,
            "from_version": from_version,
            "to_version": to_version,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if phase:
            data["phase"] = phase
        if error:
            data["error"] = error

        _LOGGER.debug("Reporting client update: status=%s, phase=%s", status, phase)
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_status(response)
            return await response.json()

    async def fetch_configuration(
        self,
        installation_id: str,
        current_version: int = 0,
    ) -> Optional[Dict[str, Any]]:
        """Fetch configuration from server."""
        url = f"{self.server_url}/api/v1/installations/{installation_id}/config"
        params = {"current_version": current_version}

        _LOGGER.debug("Fetching configuration from server")
        async with self.session.get(
            url, params=params, headers=self._get_headers()
        ) as response:
            if response.status == 204:
                _LOGGER.debug("Configuration is up-to-date")
                return None  # No update
            await self._raise_for_status(response)
            result = await response.json()
            _LOGGER.info("Received new configuration version: %s", result.get("config_version"))
            return result

    async def submit_metrics(
        self,
        installation_id: str,
        metrics: Dict[str, Any],
        health: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Submit metrics, and optionally Home Assistant health signals.

        The health key is omitted entirely when None. The server reads its
        absence as "not reported" and preserves existing health state, so a
        collection failure never resolves open problems by accident.
        """
        url = f"{self.server_url}/api/v1/installations/{installation_id}/metrics"
        data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **metrics,
        }

        if health is not None:
            data["health"] = health

        _LOGGER.debug("Submitting metrics to server")
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_status(response)
            return await response.json()

    async def report_components(
        self,
        installation_id: str,
        components: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Report the full current component inventory.

        A full snapshot every time, never a delta. The server reconciles what
        it is sent against what it holds and retires anything absent, so an
        omitted component reads as an uninstalled one.
        """
        url = self.server_url + API_COMPONENTS.format(installation_id=installation_id)
        data = {"components": components}

        _LOGGER.debug("Reporting %s components to server", len(components))
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_status(response)
            return await response.json()

    async def report_backups(
        self,
        installation_id: str,
        backups: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Report finished backups, oldest first.

        Always the batch endpoint, even for one backup: the server scores the
        entries in the order given, and one code path is enough.
        """
        url = self.server_url + API_BACKUPS_BATCH.format(installation_id=installation_id)

        _LOGGER.debug("Reporting %s backups to server", len(backups))
        async with self.session.post(
            url, json={"backups": backups}, headers=self._get_headers()
        ) as response:
            if response.status == 404:
                raise BackupReportingUnavailable(
                    f"Server has no backup reporting endpoint at {response.url}"
                )
            await self._raise_for_status(response, installation_scoped=False)
            return await response.json()

    async def submit_metrics_batch(
        self,
        installation_id: str,
        metrics_list: list,
    ) -> Dict[str, Any]:
        """Submit batch of metrics to server."""
        url = f"{self.server_url}/api/v1/installations/{installation_id}/metrics/batch"
        data = {"metrics": metrics_list}

        _LOGGER.debug("Submitting batch of %s metrics to server", len(metrics_list))
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_status(response)
            return await response.json()

    async def submit_alert(
        self,
        installation_id: str,
        severity: str,
        alert_type: str,
        title: str,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        resolved: bool = False,
        resolved_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Submit a single alert to server.
        
        Args:
            installation_id: Installation ID
            severity: Alert severity (info, warning, critical)
            alert_type: Alert type identifier (e.g., low_disk_space)
            title: Short alert title
            message: Detailed alert message
            context: Optional context data (any JSON object)
            resolved: Whether alert is already resolved
            resolved_at: When alert was resolved (ISO format)
        
        Returns:
            Response with alert_id and action (created, exists, or resolved)
        """
        url = f"{self.server_url}/api/v1/installations/{installation_id}/alerts"
        data = {
            "severity": severity,
            "type": alert_type,
            "title": title,
            "message": message,
            "triggered_at": datetime.now(timezone.utc).isoformat(),
            "resolved": resolved,
        }
        
        if context:
            data["context"] = context
        if resolved_at:
            data["resolved_at"] = resolved_at
        
        _LOGGER.debug("Submitting alert to server: type=%s, severity=%s", alert_type, severity)
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_status(response)
            result = await response.json()
            _LOGGER.info(
                "Alert submitted: id=%s, action=%s",
                result.get("alert_id"),
                result.get("action")
            )
            return result

    async def submit_alerts_batch(
        self,
        installation_id: str,
        alerts: list,
    ) -> Dict[str, Any]:
        """Submit batch of alerts to server (max 100 per batch).
        
        Args:
            installation_id: Installation ID
            alerts: List of alert dictionaries with severity, type, title, message, etc.
        
        Returns:
            Response with processed_count and results list
        """
        url = f"{self.server_url}/api/v1/installations/{installation_id}/alerts/batch"
        data = {"alerts": alerts}

        _LOGGER.debug("Submitting batch of %s alerts to server", len(alerts))
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_status(response)
            result = await response.json()
            _LOGGER.info(
                "Alert batch submitted: processed=%s",
                result.get("processed_count")
            )
            return result

    async def resolve_alert(
        self,
        installation_id: str,
        alert_type: str,
    ) -> Dict[str, Any]:
        """Resolve all unresolved alerts of a specific type.
        
        Args:
            installation_id: Installation ID
            alert_type: Alert type to resolve (e.g., low_disk_space)
        
        Returns:
            Response with resolved_count
        """
        url = f"{self.server_url}/api/v1/installations/{installation_id}/alerts/{alert_type}/resolve"
        
        _LOGGER.debug("Resolving alerts of type: %s", alert_type)
        async with self.session.post(
            url, headers=self._get_headers()
        ) as response:
            await self._raise_for_status(response)
            result = await response.json()
            _LOGGER.info(
                "Alerts resolved: type=%s, count=%s",
                alert_type,
                result.get("resolved_count")
            )
            return result

    # --- Consent-gated remote access ---------------------------------------
    #
    # Every method here passes installation_scoped=False. A 404 on an /access/
    # path means the server has no remote access, not that this installation
    # has vanished -- see RemoteAccessUnavailable.

    @staticmethod
    async def _raise_for_access_status(response) -> None:
        """Map the two answers that are not failures onto their own errors."""
        if response.status == 404:
            raise RemoteAccessUnavailable(
                f"Server has no remote access endpoint at {response.url}"
            )
        if response.status == 422:
            raise RemoteAccessConflict(await response.text())
        await HADispatchApiClient._raise_for_status(
            response, installation_scoped=False
        )

    async def fetch_pending_access(self, installation_id: str) -> Dict[str, Any]:
        """Fetch the access requests waiting on the customer.

        Returns the policy, any standing consent, and the requests themselves.
        The request bodies are written for a homeowner; pass them through to
        the notification unchanged.
        """
        url = self.server_url + API_ACCESS_PENDING.format(
            installation_id=installation_id
        )

        async with self.session.get(url, headers=self._get_headers()) as response:
            await self._raise_for_access_status(response)
            return await response.json()

    async def respond_to_access(
        self,
        installation_id: str,
        session_id: Any,
        decision: str,
        note: Optional[str] = None,
        responder: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Report what the customer decided inside Home Assistant.

        decision is "grant" or "deny" and is sent verbatim. responder names the
        Home Assistant user who acted, so the audit receipt can say who agreed
        rather than "somebody"; it is omitted when we cannot identify them.

        Raises RemoteAccessConflict if the request was already answered or has
        lapsed.
        """
        url = self.server_url + API_ACCESS_RESPOND.format(
            installation_id=installation_id, session_id=session_id
        )
        data: Dict[str, Any] = {"decision": decision}
        if note:
            data["note"] = note
        if responder:
            data["responder"] = responder

        _LOGGER.debug("Reporting access decision %s for session %s", decision, session_id)
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_access_status(response)
            return await response.json()

    async def revoke_access(
        self,
        installation_id: str,
        session_id: Any,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Close a live session from inside Home Assistant."""
        url = self.server_url + API_ACCESS_REVOKE.format(
            installation_id=installation_id, session_id=session_id
        )
        data: Dict[str, Any] = {}
        if note:
            data["note"] = note

        _LOGGER.debug("Revoking access session %s", session_id)
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_access_status(response)
            return await response.json()

    async def poll_access_payload(self, installation_id: str) -> Dict[str, Any]:
        """Long-poll for authorised work: relayed requests and screen frames.

        Same endpoint and timing as poll_access(); this returns the whole
        payload because a Remote Screen also carries WebSocket frames from the
        browser alongside the HTTP requests. A server that predates screens
        simply never sends the "frames" key.
        """
        url = self.server_url + API_ACCESS_POLL.format(
            installation_id=installation_id
        )
        timeout = aiohttp.ClientTimeout(total=ACCESS_POLL_TIMEOUT)

        async with self.session.get(
            url, headers=self._get_headers(), timeout=timeout
        ) as response:
            await self._raise_for_access_status(response)
            payload = await response.json()
            return {
                "requests": payload.get("requests") or [],
                "frames": payload.get("frames") or [],
            }

    async def post_access_frames(
        self, installation_id: str, frames: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Hand Dispatch the frames Home Assistant sent to a rendered screen."""
        url = self.server_url + API_ACCESS_FRAMES.format(
            installation_id=installation_id
        )

        async with self.session.post(
            url, json={"frames": frames}, headers=self._get_headers()
        ) as response:
            await self._raise_for_access_status(response)
            return await response.json()

    async def report_screen_devices(
        self, installation_id: str, devices: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Tell Dispatch which screens this house uses (replaces the last report)."""
        url = self.server_url + API_SCREEN_DEVICES.format(
            installation_id=installation_id
        )

        async with self.session.post(
            url, json={"devices": devices}, headers=self._get_headers()
        ) as response:
            await self._raise_for_access_status(response)
            return await response.json()

    async def poll_access(self, installation_id: str) -> List[Dict[str, Any]]:
        """Long-poll for authorised requests to run locally.

        The server holds this open for up to 25 s and returns the moment there
        is anything to do, so this is called again immediately after it
        returns. The client-side timeout only fires when the connection itself
        has stalled.
        """
        url = self.server_url + API_ACCESS_POLL.format(
            installation_id=installation_id
        )
        timeout = aiohttp.ClientTimeout(total=ACCESS_POLL_TIMEOUT)

        async with self.session.get(
            url, headers=self._get_headers(), timeout=timeout
        ) as response:
            await self._raise_for_access_status(response)
            payload = await response.json()
            return payload.get("requests") or []

    async def respond_to_exchange(
        self,
        installation_id: str,
        request_id: str,
        status: Optional[int] = None,
        headers: Optional[Dict[str, Any]] = None,
        body: Optional[str] = None,
        error: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Hand back what the local Home Assistant said, or why it could not.

        An error and a response are mutually exclusive on the server side: any
        non-empty error is recorded as a failure and the status/body ignored.
        """
        url = self.server_url + API_ACCESS_EXCHANGE.format(
            installation_id=installation_id, request_id=request_id
        )

        if error:
            data: Dict[str, Any] = {"error": error[:255]}
        else:
            data = {
                "status": status if status is not None else 200,
                "headers": headers or {},
                "body": body,
            }

        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_access_status(response)
            return await response.json()

    # --- Consent-gated remote updates --------------------------------------
    #
    # A 404 on an /updates/ path means the server has no remote updates, not
    # that this installation has vanished -- see RemoteUpdatesUnavailable.

    async def fetch_pending_updates(
        self, installation_id: str
    ) -> List[Dict[str, Any]]:
        """Fetch the updates the homeowner has consented to install.

        Only ever returns runs the server considers ready: consent has been
        granted and no agent has started them. An empty list is the common case.
        """
        url = self.server_url + API_UPDATES_PENDING.format(
            installation_id=installation_id
        )

        async with self.session.get(url, headers=self._get_headers()) as response:
            if response.status == 404:
                raise RemoteUpdatesUnavailable(
                    f"Server has no remote update endpoint at {response.url}"
                )
            await self._raise_for_status(response, installation_scoped=False)
            payload = await response.json()
            return payload.get("updates") or []

    async def report_update(
        self,
        installation_id: str,
        run_id: Any,
        status: str,
        phase: Optional[str] = None,
        backup_reference: Optional[str] = None,
        error: Optional[str] = None,
        detail: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Report a phase of a remote update.

        Called with 'started' before anything is touched, optionally 'progress'
        per phase, and a single 'success' or 'failed' to end the run. A backup
        reference sent with the backup phase is what the receipt names as the
        restore point.
        """
        url = self.server_url + API_UPDATES_REPORT.format(
            installation_id=installation_id, run_id=run_id
        )
        data: Dict[str, Any] = {
            "status": status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if phase:
            data["phase"] = phase
        if backup_reference:
            data["backup_reference"] = backup_reference
        if error:
            data["error"] = error[:2000]
        if detail:
            data["detail"] = detail

        _LOGGER.debug("Reporting update run %s: status=%s, phase=%s", run_id, status, phase)
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            if response.status == 404:
                raise RemoteUpdatesUnavailable(
                    f"Server has no remote update endpoint at {response.url}"
                )
            await self._raise_for_status(response, installation_scoped=False)
            return await response.json()

    # --- Floorplan deploy ---------------------------------------------------
    #
    # A 404 on a /floorplan/ path means the server has no floorplan deploy
    # feature, not that this installation has vanished -- see
    # FloorplanUnavailable.

    async def fetch_pending_floorplan(
        self, installation_id: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch the floorplan deploy job waiting for this installation.

        A 204 means nothing is pending, the same convention as
        fetch_configuration. Otherwise the body is the job itself: id,
        job_id, and the four asset URLs.
        """
        url = self.server_url + API_FLOORPLAN_PENDING.format(
            installation_id=installation_id
        )

        async with self.session.get(url, headers=self._get_headers()) as response:
            if response.status == 404:
                raise FloorplanUnavailable(
                    f"Server has no floorplan deploy endpoint at {response.url}"
                )
            if response.status == 204:
                return None
            await self._raise_for_status(response, installation_scoped=False)
            payload = await response.json()
            return payload or None

    async def report_floorplan(
        self,
        installation_id: str,
        job_id: Any,
        status: str,
        detail: Optional[str] = None,
        devices: Optional[List[Dict[str, Any]]] = None,
        areas: Optional[List[str]] = None,
        area_sync: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Report the outcome of applying a floorplan deploy.

        status is "done" or "failed", sent verbatim. detail is a short
        human-readable note -- what got deployed, or why it did not. devices
        is the dashboard's per-device match record (floorplan.py's _decide),
        one entry per device in the estimate, so the server can show which
        were placed and why the rest were not. areas is the house's own area
        names, and area_sync what filing the plan's devices into them did
        (areas.py); both are left out when None, as an older server expects.
        """
        url = self.server_url + API_FLOORPLAN_REPORT.format(
            installation_id=installation_id, id=job_id
        )
        data: Dict[str, Any] = {"status": status}
        if detail:
            data["detail"] = str(detail)[:2000]
        if devices is not None:
            data["devices"] = list(devices)
        if areas is not None:
            data["areas"] = list(areas)
        if area_sync is not None:
            data["area_sync"] = dict(area_sync)

        _LOGGER.debug("Reporting floorplan deploy %s: status=%s", job_id, status)
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            if response.status == 404:
                raise FloorplanUnavailable(
                    f"Server has no floorplan deploy endpoint at {response.url}"
                )
            await self._raise_for_status(response, installation_scoped=False)
            return await response.json()

    async def report_entity_catalog(
        self,
        installation_id: str,
        entities: List[Dict[str, Any]],
        truncated: bool = False,
        digest: Optional[str] = None,
    ) -> None:
        """Send the house's controllable devices (catalog.py) -- a full
        snapshot, never a delta, so the server replaces what it had.

        A 404 is EntityCatalogUnavailable (see there); anything else that is
        not a success raises as usual.
        """
        url = self.server_url + API_FLOORPLAN_ENTITIES.format(
            installation_id=installation_id
        )
        data: Dict[str, Any] = {"entities": list(entities), "truncated": bool(truncated)}
        if digest:
            data["digest"] = str(digest)
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            if response.status == 404:
                raise EntityCatalogUnavailable(
                    f"Server takes no device list at {response.url}"
                )
            await self._raise_for_status(response, installation_scoped=False)

    async def report_discovered(
        self,
        installation_id: str,
        items: List[Dict[str, Any]],
        truncated: bool = False,
    ) -> None:
        """Send what Home Assistant discovered but nobody set up (discovery.py).

        A full snapshot, never a delta: the server replaces what it had, and
        an empty list is a real report. The server answers 204. A 404 is
        DiscoveryUnavailable -- the server predates the feature -- and never
        InstallationGoneError.
        """
        url = self.server_url + API_DISCOVERED.format(installation_id=installation_id)
        data: Dict[str, Any] = {"items": list(items), "truncated": bool(truncated)}
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            if response.status == 404:
                raise DiscoveryUnavailable(
                    f"Server takes no discovered-devices report at {response.url}"
                )
            await self._raise_for_status(response, installation_scoped=False)

    # --- Managed automations ------------------------------------------------
    #
    # A 404 on either path means the server predates the feature, not that
    # this installation has vanished -- see AutomationsUnavailable.

    @staticmethod
    async def _raise_for_automations_status(response) -> None:
        if response.status == 404:
            raise AutomationsUnavailable(
                f"Server has no managed-automations endpoint at {response.url}"
            )
        await HADispatchApiClient._raise_for_status(
            response, installation_scoped=False
        )

    async def fetch_automations(self, installation_id: str) -> Dict[str, Any]:
        """The automations Dispatch wants in this house: ``{version, automations}``."""
        url = self.server_url + API_AUTOMATIONS.format(installation_id=installation_id)
        async with self.session.get(url, headers=self._get_headers()) as response:
            await self._raise_for_automations_status(response)
            payload = await response.json()
            return payload if isinstance(payload, dict) else {}

    async def report_automations_status(
        self, installation_id: str, payload: Dict[str, Any]
    ) -> None:
        """What the house did with a desired version. The server answers 204."""
        url = self.server_url + API_AUTOMATIONS_STATUS.format(
            installation_id=installation_id
        )
        async with self.session.post(
            url, json=payload, headers=self._get_headers()
        ) as response:
            await self._raise_for_automations_status(response)

    # --- Remote UI: the homeowner's own way in --------------------------------
    #
    # A 404 on a /remote-ui path means the server predates Remote UI, not that
    # this installation has vanished -- see RemoteUiUnavailable. 'enabled:
    # false' arrives as a 200 with that body.

    @staticmethod
    async def _raise_for_remote_ui_status(response) -> None:
        if response.status == 404:
            raise RemoteUiUnavailable(
                f"Server has no Remote UI endpoint at {response.url}"
            )
        if response.status in (409, 422, 429):
            raise RemoteUiRefused(response.status, (await response.text())[:500])
        await HADispatchApiClient._raise_for_status(
            response, installation_scoped=False
        )

    async def fetch_remote_ui(self, installation_id: str) -> Dict[str, Any]:
        """Fetch the desired Remote UI state for this house.

        The body carries enabled, hostname, relay, protocol_version,
        trusted_proxies, ranges_version, certificate and config_version.
        When enabled is false every other field may be null.
        """
        url = self.server_url + API_REMOTE_UI.format(installation_id=installation_id)

        async with self.session.get(url, headers=self._get_headers()) as response:
            await self._raise_for_remote_ui_status(response)
            payload = await response.json()
            return payload if isinstance(payload, dict) else {}

    async def sign_remote_ui_csr(
        self, installation_id: str, csr_pem: str
    ) -> Dict[str, Any]:
        """Have the house's certificate signing request signed.

        Only the request leaves the house; the key it was signed with never
        does. Returns fullchain_pem and expires_at. Raises RemoteUiRefused on
        409 (not switched on), 422 (CN/SAN is not the hostname) or 429 (signed
        in the last 24 hours).
        """
        url = self.server_url + API_REMOTE_UI_CSR.format(installation_id=installation_id)

        _LOGGER.debug("Asking Dispatch to sign the Remote UI certificate request")
        async with self.session.post(
            url, json={"csr_pem": csr_pem}, headers=self._get_headers()
        ) as response:
            await self._raise_for_remote_ui_status(response)
            return await response.json()

    async def mint_remote_ui_token(
        self, installation_id: str, aes_key_hex: str, aes_iv_hex: str,
        protocol_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Mint the relay token for the house's own channel keyset.

        The house generates aes_key (32 bytes) and aes_iv (16 bytes) and sends
        them as hex; the server seals them into a Fernet token the relay can
        open and stores nothing but an audit line. ``protocol_version`` is the
        newest relay protocol this house's snitun speaks; the server mints for
        the lower of that and its own. Returns token, valid and protocol_version.
        """
        url = self.server_url + API_REMOTE_UI_TOKEN.format(installation_id=installation_id)
        data: Dict[str, Any] = {"aes_key": aes_key_hex, "aes_iv": aes_iv_hex}
        if protocol_version is not None:
            data["protocol_version"] = protocol_version

        _LOGGER.debug("Asking Dispatch to mint a Remote UI relay token")
        async with self.session.post(
            url, json=data, headers=self._get_headers()
        ) as response:
            await self._raise_for_remote_ui_status(response)
            return await response.json()

    async def report_remote_ui_status(
        self, installation_id: str, payload: Dict[str, Any]
    ) -> None:
        """Report how the house's Remote UI is doing. The server answers 204."""
        url = self.server_url + API_REMOTE_UI_STATUS.format(installation_id=installation_id)

        async with self.session.post(
            url, json=payload, headers=self._get_headers()
        ) as response:
            await self._raise_for_remote_ui_status(response)

    # --- Enhanced permissions ("Hands-off remote configuration") ------------
    #
    # A 404 on either path means the server predates the feature, not that
    # this installation has vanished -- see EnhancedPermissionsUnavailable.

    @staticmethod
    async def _raise_for_enhanced_status(response) -> None:
        if response.status == 404:
            raise EnhancedPermissionsUnavailable(
                f"Server has no enhanced-permissions endpoint at {response.url}"
            )
        await HADispatchApiClient._raise_for_status(
            response, installation_scoped=False
        )

    async def fetch_enhanced_permissions(self, installation_id: str) -> Dict[str, Any]:
        """What the server has on record for this house.

        ``{granted, grant_id, method, granted_at, granted_by, off_switch_url}``;
        everything but ``granted`` may be null.
        """
        url = self.server_url + API_ENHANCED_PERMISSIONS.format(
            installation_id=installation_id
        )
        async with self.session.get(url, headers=self._get_headers()) as response:
            await self._raise_for_enhanced_status(response)
            payload = await response.json()
            return payload if isinstance(payload, dict) else {}

    async def revoke_enhanced_permissions(self, installation_id: str) -> None:
        """The homeowner turned it off from Home Assistant. The server answers 204."""
        url = self.server_url + API_ENHANCED_PERMISSIONS_REVOKE.format(
            installation_id=installation_id
        )
        _LOGGER.debug("Telling Dispatch the homeowner turned enhanced permissions off")
        async with self.session.post(url, json={}, headers=self._get_headers()) as response:
            await self._raise_for_enhanced_status(response)

    async def download_floorplan_asset(self, url: str, dest_path: Any) -> int:
        """Stream one authenticated floorplan asset to a local file.

        Unlike a self-update archive (updater.py), these assets live on the
        same Dispatch server as every other v1 call, so the installation's
        bearer token goes with the request. Streamed in fixed-size chunks
        rather than buffered whole in memory -- a GLB or a full-resolution
        backplate can be tens of megabytes -- and capped so a misbehaving or
        compromised server cannot make this agent fill the disk.

        Returns the number of bytes written.
        """
        written = 0
        async with self.session.get(url, headers=self._get_headers()) as response:
            await self._raise_for_status(response, installation_scoped=False)
            with open(dest_path, "wb") as handle:
                async for chunk in response.content.iter_chunked(
                    FLOORPLAN_DOWNLOAD_CHUNK_BYTES
                ):
                    written += len(chunk)
                    if written > FLOORPLAN_MAX_ASSET_BYTES:
                        raise ValueError(
                            f"Floorplan asset from {url} exceeded "
                            f"{FLOORPLAN_MAX_ASSET_BYTES} bytes; aborted"
                        )
                    handle.write(chunk)
        return written

