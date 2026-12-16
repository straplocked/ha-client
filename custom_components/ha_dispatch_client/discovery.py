"""What Home Assistant found on the network but nobody set up -- reported only.

Home Assistant notices a Hue bridge, a TV or a speaker on the network by
itself (zeroconf, SSDP, DHCP, ...) and offers it under Settings -> Devices &
services as "Discovered". A technician planning a house wants to see that
list without being in front of it. This module reports it to Dispatch, and
does nothing else: it never starts, continues or aborts a config flow.
Pairing -- pressing a Hue bridge's button, accepting a TV's prompt -- is done
on site, in the house's own Home Assistant.

What is in the report, and why:

- Every config flow in progress whose ``context.source`` is a discovery
  source (``DISCOVERY_SOURCES``). A flow a person started -- ``user``,
  ``reauth``, ``reconfigure`` -- is never in it: that is someone at the
  keyboard, not something waiting.
- Every config entry with ``source == "ignore"``, as ``ignored: true``:
  somebody pressed Ignore in Home Assistant, which is worth knowing before
  someone asks the homeowner why the TV is not set up.

Each item's ``key`` is stable across runs, restarts and rediscoveries, because
the server keys on it: ``<domain>:<unique_id>``, or, for a flow that has not
set a unique id, ``<domain>:h:<sha1(host or name)[:12]>``. Never the flow id,
which is new every time Home Assistant rediscovers the same device.

A full snapshot every time, never a delta (the server replaces what it had;
an empty list is a real report: nothing is waiting). Sent when its digest
changes -- checked in memory on the coordinator cycle, which is cheap -- and
at least every ``DISCOVERY_REFRESH_SECONDS``. A 404 means a server that
predates the feature: asked once per run, never mistaken for the installation
having gone. Design: docs/technical/discovery-report.md.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from typing import Any, Dict, Iterable, List, Optional, Tuple

import aiohttp

from homeassistant.core import HomeAssistant

from .api_client import DiscoveryUnavailable
from .const import (
    DISCOVERY_DOMAIN_MAX,
    DISCOVERY_KEY_MAX,
    DISCOVERY_LIMIT,
    DISCOVERY_REFRESH_SECONDS,
    DISCOVERY_SOURCE_IGNORE,
    DISCOVERY_SOURCES,
    DISCOVERY_TEXT_MAX,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

_SOFT_ERRORS = (AttributeError, KeyError, TypeError, ValueError)

# The server refuses a whole report over one bad domain, so an item whose
# handler does not look like an integration domain is left out instead.
_DOMAIN_RE = re.compile(r"^[a-z0-9_]+$")


def _text(value: Any) -> Optional[str]:
    """A display string, trimmed and capped, or None."""
    if value is None:
        return None
    text = str(value).strip()
    return text[:DISCOVERY_TEXT_MAX] or None


def _sha1_12(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:12]


def discovery_key(domain: str, unique_id: Any, host: Optional[str], name: Optional[str]) -> str:
    """The stable key for one discovered device. Pure; tested directly.

    ``<domain>:<unique_id>`` when Home Assistant knows the device's unique id;
    ``<domain>:h:<sha1(host or name)[:12]>`` when it does not. A key that
    would not fit the server's column (a very long unique id) is hashed the
    same way under ``u:`` rather than cut, so it stays unique and stable.
    """
    uid = _text(unique_id) if unique_id is not None else None
    if uid:
        key = f"{domain}:{uid}"
        if len(key) <= DISCOVERY_KEY_MAX:
            return key
        return f"{domain}:u:{_sha1_12(uid)}"
    return f"{domain}:h:{_sha1_12(host or name or '')}"


def _item(
    domain: Any, source: Any, unique_id: Any, name: Any, host: Any, ignored: bool
) -> Optional[Dict[str, Any]]:
    domain = str(domain or "")
    if not _DOMAIN_RE.match(domain) or len(domain) > DISCOVERY_DOMAIN_MAX:
        return None
    if domain == DOMAIN:
        return None
    name = _text(name)
    host = _text(host)
    return {
        "key": discovery_key(domain, unique_id, host, name),
        "domain": domain,
        "source": str(source),
        "name": name,
        "host": host,
        "ignored": bool(ignored),
    }


def _flows_in_progress(hass: HomeAssistant) -> Iterable[Any]:
    manager = getattr(getattr(hass, "config_entries", None), "flow", None)
    progress = getattr(manager, "async_progress", None)
    if progress is None:
        return []
    try:
        return list(progress() or [])
    except Exception as err:  # noqa: BLE001 - best-effort, never costs the poll
        _LOGGER.debug("Could not read config flows in progress: %s", err)
        return []


def _config_entries(hass: HomeAssistant) -> Iterable[Any]:
    entries = getattr(getattr(hass, "config_entries", None), "async_entries", None)
    if entries is None:
        return []
    try:
        return list(entries() or [])
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Could not read config entries: %s", err)
        return []


def _get(obj: Any, key: str) -> Any:
    """A flow result is a dict in Home Assistant; read it either way."""
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def collect_discovered(hass: HomeAssistant) -> Tuple[List[Dict[str, Any]], bool]:
    """Everything discovered and not set up, sorted by key, and whether the
    list was cut at DISCOVERY_LIMIT."""
    by_key: Dict[str, Dict[str, Any]] = {}

    for flow in _flows_in_progress(hass):
        try:
            context = _get(flow, "context") or {}
            if not isinstance(context, dict):
                continue
            source = context.get("source")
            if source not in DISCOVERY_SOURCES:
                continue
            placeholders = context.get("title_placeholders") or {}
            if not isinstance(placeholders, dict):
                placeholders = {}
            host = placeholders.get("host") or context.get("host")
            name = placeholders.get("name") or placeholders.get("model") or host
            item = _item(
                _get(flow, "handler"), source, context.get("unique_id"), name, host, False
            )
        except _SOFT_ERRORS as err:
            _LOGGER.debug("Skipping a discovered flow: %s", err)
            continue
        if item is not None:
            # The same device found twice (zeroconf and SSDP) is one device.
            by_key.setdefault(item["key"], item)

    for entry in _config_entries(hass):
        try:
            if getattr(entry, "source", None) != DISCOVERY_SOURCE_IGNORE:
                continue
            item = _item(
                getattr(entry, "domain", None),
                DISCOVERY_SOURCE_IGNORE,
                getattr(entry, "unique_id", None),
                getattr(entry, "title", None),
                None,
                True,
            )
        except _SOFT_ERRORS as err:
            _LOGGER.debug("Skipping an ignored config entry: %s", err)
            continue
        if item is not None:
            # Ignored is the truer status if a flow for it is also open.
            by_key[item["key"]] = item

    items = sorted(by_key.values(), key=lambda item: item["key"])
    truncated = len(items) > DISCOVERY_LIMIT
    return items[:DISCOVERY_LIMIT], truncated


def discovered_digest(items: List[Dict[str, Any]], truncated: bool) -> str:
    """A stable fingerprint, so an unchanged list is not sent again."""
    blob = json.dumps(
        {"items": items, "truncated": truncated}, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class HADispatchDiscovery:
    """Sends the discovered-devices list when it changes. Cannot raise into the poll."""

    def __init__(self, hass: HomeAssistant, coordinator, clock=time.monotonic) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.available = True
        self._clock = clock
        self._sent_digest: Optional[str] = None
        self._sent_at: Optional[float] = None

    async def async_tick(self) -> None:
        try:
            await self._async_tick()
        except Exception as err:  # noqa: BLE001 - must never cost the metrics poll
            _LOGGER.error("Unexpected error reporting discovered devices: %s", err)

    async def _async_tick(self) -> None:
        if not self.available:
            return
        items, truncated = collect_discovered(self.hass)
        digest = discovered_digest(items, truncated)
        now = self._clock()
        if (
            digest == self._sent_digest
            and self._sent_at is not None
            and now - self._sent_at < DISCOVERY_REFRESH_SECONDS
        ):
            return
        try:
            await self.coordinator.api_client.report_discovered(
                self.coordinator.installation_id, items, truncated=truncated
            )
        except DiscoveryUnavailable:
            _LOGGER.info("This Dispatch server takes no discovered-devices list; not sending it again")
            self.available = False
            return
        except (aiohttp.ClientError, TimeoutError, KeyError, ValueError) as err:
            _LOGGER.debug("Could not report discovered devices: %s", err)
            return
        self._sent_digest = digest
        self._sent_at = now
        if truncated:
            _LOGGER.warning("The discovered-devices list was cut at %d", DISCOVERY_LIMIT)
