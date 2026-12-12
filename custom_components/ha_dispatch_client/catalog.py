"""The house's controllable devices, as a list Dispatch's room editor offers.

The estimate a floor plan is rendered from lists what was priced, not what
the house has: a showroom's TVs, a Hue lamp plugged in last week and a Hue
scene are in Home Assistant and in no line item. A technician putting the
house's controls into rooms needs to see all of them, so this collects every
entity a room panel can show or drive and Dispatch stores it. Dragging one of
them into a room becomes an "added:<entity id>" correction (see
floorplan.py's async_plan_devices), and the next deploy places it.

What is in it, and why:

- Entities in FLOORPLAN_CATALOG_DOMAINS, plus sensors and binary sensors only
  of the device classes a room reads out (temperature, motion, a door). A
  house has hundreds of diagnostic sensors nobody wants on a wall panel.
- Never a hidden entity, a config or diagnostic entity, or one of this
  integration's own: the homeowner or the integration that made it already
  said it is not a control.
- Per entity: id, name, domain, device class, area, the integration that
  provides it (`platform` -- how "hue" or "webostv" becomes visible to the
  technician), the device's manufacturer and model, and whether it is a group
  (a Hue room or zone is a light entity standing for several bulbs).

It is a full snapshot every time, never a delta -- the server replaces what it
had, the same rule as the component inventory -- and it is sent only when it
changes, or at least every FLOORPLAN_CATALOG_REFRESH_SECONDS, never on every
60 s poll. Registry reads are best-effort: a host with no registries still
reports what its states say.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import aiohttp

from homeassistant.core import HomeAssistant

from .api_client import EntityCatalogUnavailable
from .areas import entity_areas
from .const import (
    DOMAIN,
    FLOORPLAN_CATALOG_DOMAINS,
    FLOORPLAN_CATALOG_LIMIT,
    FLOORPLAN_CATALOG_REFRESH_SECONDS,
    FLOORPLAN_CATALOG_SENSOR_CLASSES,
)

_LOGGER = logging.getLogger(__name__)

_SOFT_ERRORS = (AttributeError, KeyError, TypeError, ValueError)


def _registries(hass: HomeAssistant) -> Tuple[Dict[str, Any], Any]:
    """(entity registry entries by id, device registry), each empty/None when
    unreadable."""
    try:
        from homeassistant.helpers import device_registry, entity_registry
    except ImportError:
        return {}, None
    try:
        entities = dict(getattr(entity_registry.async_get(hass), "entities", {}) or {})
    except Exception as err:  # noqa: BLE001 - best-effort, see the module docstring
        _LOGGER.debug("Entity registry unavailable for the device list: %s", err)
        entities = {}
    try:
        devices = device_registry.async_get(hass)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Device registry unavailable for the device list: %s", err)
        devices = None
    return entities, devices


def _wanted(domain: str, device_class: str) -> bool:
    if domain in FLOORPLAN_CATALOG_DOMAINS:
        return True
    return device_class in FLOORPLAN_CATALOG_SENSOR_CLASSES.get(domain, ())


def _text(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(getattr(value, "value", value)).strip()
    return text or None


def collect_entity_catalog(hass: HomeAssistant) -> Tuple[List[Dict[str, Any]], bool]:
    """Every controllable entity in the house, sorted by id, and whether the
    list was cut at FLOORPLAN_CATALOG_LIMIT."""
    registry, devices = _registries(hass)
    areas = entity_areas(hass)

    catalog: List[Dict[str, Any]] = []
    for state in hass.states.async_all():
        try:
            entity_id = str(state.entity_id)
            domain = entity_id.split(".", 1)[0]
            attributes = dict(getattr(state, "attributes", {}) or {})
            device_class = str(attributes.get("device_class") or "")
            if not _wanted(domain, device_class):
                continue

            entry = registry.get(entity_id)
            platform = _text(getattr(entry, "platform", None))
            if entry is not None and (
                getattr(entry, "hidden_by", None)
                or getattr(entry, "disabled_by", None)
                or getattr(entry, "entity_category", None)
            ):
                continue
            if platform == DOMAIN:
                continue

            manufacturer = model = None
            device_id = getattr(entry, "device_id", None)
            if device_id and devices is not None:
                getter = getattr(devices, "async_get", None)
                device = getter(device_id) if getter is not None else None
                manufacturer = _text(getattr(device, "manufacturer", None))
                model = _text(getattr(device, "model", None))

            area = areas.get(entity_id) or {}
            catalog.append(
                {
                    "entity_id": entity_id,
                    "name": str(getattr(state, "name", None) or entity_id)[:255],
                    "domain": domain,
                    "device_class": device_class or None,
                    "area": area.get("area"),
                    "platform": platform,
                    "manufacturer": manufacturer,
                    "model": model,
                    # A Hue room/zone, or any HA group of lights: one switch
                    # standing for several bulbs.
                    "group": bool(
                        attributes.get("is_hue_group")
                        or (domain == "light" and isinstance(attributes.get("entity_id"), (list, tuple)))
                    ),
                }
            )
        except _SOFT_ERRORS as err:
            _LOGGER.debug("Skipping an entity in the device list: %s", err)

    catalog.sort(key=lambda item: item["entity_id"])
    truncated = len(catalog) > FLOORPLAN_CATALOG_LIMIT
    return catalog[:FLOORPLAN_CATALOG_LIMIT], truncated


def catalog_digest(entities: List[Dict[str, Any]]) -> str:
    """A stable fingerprint, so an unchanged list is not sent again."""
    blob = json.dumps(entities, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class HADispatchEntityCatalog:
    """Sends the device list when it changes. Cannot raise into the poll."""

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
            _LOGGER.error("Unexpected error reporting the device list: %s", err)

    async def _async_tick(self) -> None:
        if not self.available:
            return
        entities, truncated = collect_entity_catalog(self.hass)
        digest = catalog_digest(entities)
        now = self._clock()
        if (
            digest == self._sent_digest
            and self._sent_at is not None
            and now - self._sent_at < FLOORPLAN_CATALOG_REFRESH_SECONDS
        ):
            return
        try:
            await self.coordinator.api_client.report_entity_catalog(
                self.coordinator.installation_id, entities, truncated=truncated, digest=digest
            )
        except EntityCatalogUnavailable:
            _LOGGER.info("This Dispatch server takes no device list; not sending it again")
            self.available = False
            return
        except (aiohttp.ClientError, TimeoutError, KeyError, ValueError) as err:
            _LOGGER.debug("Could not report the device list: %s", err)
            return
        self._sent_digest = digest
        self._sent_at = now
        if truncated:
            _LOGGER.warning(
                "The device list was cut at %d entities", FLOORPLAN_CATALOG_LIMIT
            )
