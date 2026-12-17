"""Managed automations: templates in Dispatch, written into the house's own
``automations.yaml`` so they appear -- and can be edited -- in Settings ->
Automations like any other.

Dispatch renders a technician's template ("Open and close", "Lights at
sunset", ...) into Home Assistant automation config and serves the house's
whole desired list at ``GET .../automations``. This module polls it on the
coordinator cycle and makes ``automations.yaml`` match. It is not a dumb
writer; it is the last line of defence for the homeowner's house:

- **Only under the grant.** Nothing is written unless THIS client's own
  enhanced-permissions record says granted -- asked once more before a "no"
  is believed, the same rule as filing devices into areas (floorplan.py).
  Not granted: nothing written, reported ``refused`` / ``enhanced_permissions``.
  A grant revoked later leaves what is there; nothing is removed.
- **A local refusal policy, per automation.** An allowlist, recursive through
  ``choose`` / ``if`` / ``sequence`` / ``default`` blocks: triggers
  ``time|sun|state|homeassistant``, conditions ``time|sun|state|and|or|not``
  (and ``trigger``, which a two-trigger template needs to tell which fired),
  action services only in ``light|switch|media_player|scene``, plus ``delay``.
  A template marker (``{{``, ``{%``, ``{#``) anywhere -- in any string, any
  key -- rejects the automation: server content is data, never code. A
  rejected automation is reported in ``rejected`` with why, is not written,
  and any earlier copy of it is taken out; its valid siblings are still
  written.
- **Only ours.** Only entries whose ``id`` starts ``ha_dispatch_`` are
  touched. Every other automation in the file keeps its content and its
  place. Ours are replaced in place, new ones appended, absent ones removed.
- **The file Home Assistant's editor writes, written its way.** Load the
  list, merge by id, dump with Home Assistant's own YAML dumper, write
  atomically -- and only when the merged list differs from what is on disk;
  then ``automation.reload``. A file carrying a YAML tag (``!secret``,
  ``!include``) is refused rather than re-dumped, because re-dumping would
  inline the secret into plain text.
- **Only where it is loaded.** If ``configuration.yaml`` has no
  ``automation: !include automations.yaml`` (scanned line by line, never
  parsed or re-written), the state is ``unsupported`` /
  ``no_automations_yaml`` and nothing is written.

Never restarts Home Assistant, never edits ``configuration.yaml``. A desired
version equal to the last one applied writes nothing -- even if the homeowner
has since edited one of ours in the UI; that edit is overwritten on the next
change of version, as each automation's description says. The last applied
version is persisted so a restart does not count as a change.

Status (``POST .../automations/status``) is sent when the version or state
changes and at least every ``AUTOMATION_STATUS_REFRESH_SECONDS``. A 404 on
either path means a server that predates the feature: asked once per run,
never mistaken for the installation having gone.

Design: docs/technical/managed-automations.md.
"""
from __future__ import annotations

import copy
import logging
import os
import re
import stat
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
import yaml

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .api_client import AutomationsUnavailable
from .const import (
    AUTOMATION_ACTION_DOMAINS,
    AUTOMATION_CONDITIONS,
    AUTOMATION_ID_PATTERN,
    AUTOMATION_ID_PREFIX,
    AUTOMATION_MODES,
    AUTOMATION_REASON_NO_GRANT,
    AUTOMATION_REASON_NO_INCLUDE,
    AUTOMATION_STATE_APPLIED,
    AUTOMATION_STATE_FAILED,
    AUTOMATION_STATE_REFUSED,
    AUTOMATION_STATE_UNSUPPORTED,
    AUTOMATION_STATUS_REFRESH_SECONDS,
    AUTOMATION_STORAGE_KEY,
    AUTOMATION_STORAGE_VERSION,
    AUTOMATION_TEMPLATE_MARKERS,
    AUTOMATION_TRIGGERS,
    AUTOMATIONS_FILENAME,
)
from .http_config import write_atomic

_LOGGER = logging.getLogger(__name__)

_ID_RE = re.compile(AUTOMATION_ID_PATTERN)
_SERVICE_RE = re.compile(r"^[a-z0-9_]+$")
_REASON_MAX = 120
# Deeper than any template renders; a bound so a hostile payload cannot
# recurse the checker into the ground.
_MAX_DEPTH = 12

# The keys each kind of thing may carry. Anything else rejects the automation.
_TOP_KEYS = frozenset({"id", "alias", "description", "mode", "triggers", "conditions", "actions"})
_COMMON_STEP_KEYS = frozenset({"alias", "enabled", "continue_on_error"})
_CALL_KEYS = _COMMON_STEP_KEYS | {"action", "service", "target", "data", "entity_id", "metadata"}
_CHOOSE_KEYS = _COMMON_STEP_KEYS | {"choose", "default"}
_CHOOSE_OPTION_KEYS = frozenset({"alias", "conditions", "sequence"})
_IF_KEYS = _COMMON_STEP_KEYS | {"if", "then", "else"}
_DELAY_KEYS = _COMMON_STEP_KEYS | {"delay"}
_SEQUENCE_KEYS = _COMMON_STEP_KEYS | {"sequence"}

# The order Home Assistant's own editor writes an automation's keys in.
_KEY_ORDER = ("id", "alias", "description", "mode", "triggers", "conditions", "actions")

# A top-level line that includes automations.yaml: ``automation:`` or a
# labelled ``automation ui:``, ``!include``, the file name, quoted or not.
_INCLUDE_RE = re.compile(
    r"""^automation(?:\s+[^:#\s][^:#]*)?:\s+!include\s+(["']?)automations\.yaml\1\s*(?:#.*)?$"""
)


class AutomationsFileError(Exception):
    """automations.yaml cannot be safely merged; ``code`` goes in the status."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# --- the refusal policy (pure) ----------------------------------------------


def _as_list(value: Any) -> List[Any]:
    """Home Assistant's ensure_list: one item is a list of one."""
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def has_template(value: Any) -> bool:
    """Whether a template marker appears in any string or key, at any depth."""
    if isinstance(value, str):
        return any(marker in value for marker in AUTOMATION_TEMPLATE_MARKERS)
    if isinstance(value, dict):
        return any(has_template(k) or has_template(v) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return any(has_template(item) for item in value)
    return False


def _unknown_key(item: Dict[str, Any], allowed: frozenset) -> Optional[str]:
    for key in item:
        if key not in allowed:
            return f"key_not_allowed:{key}"
    return None


def _check_trigger(trigger: Any) -> Optional[str]:
    if not isinstance(trigger, dict):
        return "malformed:trigger"
    kind = trigger.get("trigger", trigger.get("platform"))
    if kind not in AUTOMATION_TRIGGERS:
        return f"trigger_not_allowed:{kind}"
    return None


def _check_conditions(conditions: Any, depth: int) -> Optional[str]:
    if depth > _MAX_DEPTH:
        return "malformed:too_deep"
    for condition in _as_list(conditions):
        if not isinstance(condition, dict):
            return "condition_not_allowed:shorthand"
        kind = condition.get("condition")
        if kind not in AUTOMATION_CONDITIONS:
            return f"condition_not_allowed:{kind}"
        if kind in ("and", "or", "not"):
            nested = condition.get("conditions")
            if not _as_list(nested):
                return f"malformed:{kind}"
            reason = _check_conditions(nested, depth + 1)
            if reason:
                return reason
    return None


def _check_actions(actions: Any, depth: int) -> Optional[str]:
    if depth > _MAX_DEPTH:
        return "malformed:too_deep"
    for action in _as_list(actions):
        if not isinstance(action, dict):
            return "malformed:action"
        reason = _check_action(action, depth)
        if reason:
            return reason
    return None


def _check_action(action: Dict[str, Any], depth: int) -> Optional[str]:
    if "action" in action or "service" in action:
        if "action" in action and "service" in action:
            return "malformed:action"
        name = action.get("action", action.get("service"))
        if not isinstance(name, str):
            return "malformed:action"
        domain, _, service = name.partition(".")
        if domain not in AUTOMATION_ACTION_DOMAINS or not _SERVICE_RE.match(service):
            return f"action_not_allowed:{name}"
        return _unknown_key(action, _CALL_KEYS)

    if "choose" in action:
        reason = _unknown_key(action, _CHOOSE_KEYS)
        if reason:
            return reason
        options = _as_list(action.get("choose"))
        if not options:
            return "malformed:choose"
        for option in options:
            if not isinstance(option, dict):
                return "malformed:choose"
            reason = (
                _unknown_key(option, _CHOOSE_OPTION_KEYS)
                or _check_conditions(option.get("conditions"), depth + 1)
                or _check_actions(option.get("sequence"), depth + 1)
            )
            if reason:
                return reason
        return _check_actions(action.get("default"), depth + 1)

    if "if" in action:
        if "then" not in action:
            return "malformed:if"
        return (
            _unknown_key(action, _IF_KEYS)
            or _check_conditions(action.get("if"), depth + 1)
            or _check_actions(action.get("then"), depth + 1)
            or _check_actions(action.get("else"), depth + 1)
        )

    if "delay" in action:
        return _unknown_key(action, _DELAY_KEYS)

    if "sequence" in action:
        return _unknown_key(action, _SEQUENCE_KEYS) or _check_actions(
            action.get("sequence"), depth + 1
        )

    kind = next((k for k in action if k not in _COMMON_STEP_KEYS), None)
    return f"action_not_allowed:{kind}"


def check_automation(item: Any) -> Optional[str]:
    """Why this automation is refused, or None if it may be written. Pure."""
    if not isinstance(item, dict):
        return "malformed"
    automation_id = item.get("id")
    if not isinstance(automation_id, str) or not _ID_RE.match(automation_id):
        return "invalid_id"
    if has_template(item):
        return "template_not_allowed"
    reason = _unknown_key(item, _TOP_KEYS)
    if reason:
        return reason
    for key in ("alias", "description"):
        if key in item and not isinstance(item[key], str):
            return f"malformed:{key}"
    if "mode" in item and item["mode"] not in AUTOMATION_MODES:
        return "malformed:mode"

    triggers = _as_list(item.get("triggers"))
    if not triggers:
        return "malformed:triggers"
    for trigger in triggers:
        reason = _check_trigger(trigger)
        if reason:
            return reason

    reason = _check_conditions(item.get("conditions"), 0)
    if reason:
        return reason

    if not _as_list(item.get("actions")):
        return "malformed:actions"
    return _check_actions(item.get("actions"), 0)


def _canonical(item: Dict[str, Any]) -> Dict[str, Any]:
    """A plain copy, keys in the order Home Assistant's editor writes them."""
    item = copy.deepcopy(item)
    ordered = {key: item.pop(key) for key in _KEY_ORDER if key in item}
    ordered.update(item)
    return ordered


def sort_automations(
    automations: Any,
) -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
    """(accepted, rejected) for the server's list. Pure; tested directly.

    ``rejected`` maps each refused automation's id (or ``index:<n>`` when it
    has none worth quoting) to why.
    """
    accepted: List[Dict[str, Any]] = []
    rejected: Dict[str, str] = {}
    seen = set()
    for index, item in enumerate(_as_list(automations)):
        raw_id = item.get("id") if isinstance(item, dict) else None
        label = raw_id if isinstance(raw_id, str) and raw_id else f"index:{index}"
        label = label[:191]
        reason = check_automation(item)
        if reason is None and raw_id in seen:
            # Keyed by position: the first copy is the one applied.
            label, reason = f"index:{index}", "duplicate_id"
        if reason is not None:
            rejected[label] = reason[:_REASON_MAX]
            continue
        seen.add(raw_id)
        accepted.append(_canonical(item))
    return accepted, rejected


# --- automations.yaml (blocking I/O: call through the executor) -------------


class _TagRefusingLoader(yaml.SafeLoader):
    """SafeLoader that stops at any local tag (``!secret``, ``!include``, ...).

    Home Assistant's own loader would resolve those, and re-dumping would
    write the resolved value -- a secret, in plain text -- back into the
    file. Refusing is the only safe answer.
    """


class _TaggedYaml(Exception):
    pass


def _refuse_tag(loader, tag_suffix, node):
    raise _TaggedYaml(tag_suffix)


_TagRefusingLoader.add_multi_constructor("!", _refuse_tag)


def automations_included(configuration: Path) -> bool:
    """Whether configuration.yaml loads automations.yaml. Read-only, line scan.

    Only a line starting at column 0 counts, so a commented-out or indented
    include is correctly not one. The file is never parsed or re-written.
    """
    try:
        raw = Path(configuration).read_bytes()
    except OSError:
        return False
    text = raw.decode("utf-8", errors="replace").lstrip("﻿")
    return any(_INCLUDE_RE.match(line) for line in text.splitlines())


def load_automations(path: Path) -> List[Any]:
    """The list in automations.yaml; [] when the file is absent or empty."""
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError:
        return []
    except OSError as err:
        raise AutomationsFileError("automations_yaml_unreadable") from err
    try:
        data = yaml.load(raw.decode("utf-8-sig"), Loader=_TagRefusingLoader)  # noqa: S506 - SafeLoader subclass
    except _TaggedYaml as err:
        raise AutomationsFileError("automations_yaml_has_tags") from err
    except (yaml.YAMLError, UnicodeDecodeError) as err:
        raise AutomationsFileError("automations_yaml_invalid") from err
    if data is None:
        return []
    if not isinstance(data, list):
        raise AutomationsFileError("automations_yaml_not_a_list")
    return data


def _is_ours(entry: Any) -> bool:
    return isinstance(entry, dict) and str(entry.get("id") or "").startswith(AUTOMATION_ID_PREFIX)


def managed_ids(entries: List[Any]) -> List[str]:
    """The ids of ours in a loaded list, in file order."""
    return [str(entry["id"]) for entry in entries if _is_ours(entry)]


def merge_automations(existing: List[Any], ours: List[Dict[str, Any]]) -> List[Any]:
    """The file's list with ours made to match. Pure; tested directly.

    Every entry that is not ours stays, unchanged, in its place. One of ours
    that is wanted is replaced in place; one that is not wanted (or a second
    copy of one) is removed; a wanted one not yet in the file is appended in
    the server's order.
    """
    wanted = {item["id"]: item for item in ours}
    placed = set()
    merged: List[Any] = []
    for entry in existing:
        if not _is_ours(entry):
            merged.append(entry)
            continue
        entry_id = str(entry["id"])
        if entry_id in wanted and entry_id not in placed:
            merged.append(copy.deepcopy(wanted[entry_id]))
            placed.add(entry_id)
    for item in ours:
        if item["id"] not in placed:
            merged.append(copy.deepcopy(item))
    return merged


def dump_automations(data: List[Any]) -> str:
    """Home Assistant's own YAML dumper, so the file reads as its editor writes it."""
    try:
        from homeassistant.util.yaml import dump
    except ImportError:  # pragma: no cover - always present in Home Assistant
        dump = None
    if dump is not None:
        return dump(data)
    return yaml.dump(
        data, Dumper=yaml.SafeDumper, default_flow_style=False,
        allow_unicode=True, sort_keys=False,
    )


def apply_automations_file(path: Path, ours: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    """Make automations.yaml hold exactly ``ours`` among its managed entries.

    Returns (wrote, ids of ours now in the file). Writes only when the merged
    list differs from what is on disk, atomically, keeping the file's mode
    and following a symlink to the file it points at.
    """
    target = Path(os.path.realpath(path))
    existing = load_automations(target)
    merged = merge_automations(existing, ours)
    if merged == existing and target.exists():
        return False, managed_ids(existing)
    try:
        mode = stat.S_IMODE(target.stat().st_mode)
    except FileNotFoundError:
        mode = 0o644
    try:
        write_atomic(target, dump_automations(merged).encode("utf-8"), mode)
    except OSError as err:
        raise AutomationsFileError("write_failed") from err
    return True, managed_ids(merged)


def read_managed_ids(path: Path) -> Optional[List[str]]:
    """Ours currently in the file, or None if it cannot be read. Read-only."""
    try:
        return managed_ids(load_automations(path))
    except AutomationsFileError:
        return None


# --- the poller --------------------------------------------------------------



def prune_stale_entities(hass: HomeAssistant, keep: List[str]) -> List[str]:
    """Remove the entity-registry rows of managed automations no longer in
    automations.yaml, and return the entity ids removed.

    Home Assistant's own editor does this when it deletes an automation. A
    reload alone leaves the row behind, restored as an ``unavailable``
    automation that the health report then flags -- so a removal from
    Dispatch would show up as a fault in the house. Only rows this client
    owns are touched: platform ``automation`` and a unique id matching
    AUTOMATION_ID_PATTERN. Best-effort: a registry that cannot be read
    removes nothing.
    """
    try:
        from homeassistant.helpers import entity_registry
        registry = entity_registry.async_get(hass)
        entries = list((getattr(registry, "entities", {}) or {}).values())
    except Exception as err:  # noqa: BLE001 - never costs the apply
        _LOGGER.debug("Could not read the entity registry: %s", err)
        return []
    keep_set = set(keep)
    removed: List[str] = []
    for entry in entries:
        unique_id = getattr(entry, "unique_id", None)
        if getattr(entry, "platform", None) != "automation":
            continue
        if not isinstance(unique_id, str) or not re.match(AUTOMATION_ID_PATTERN, unique_id):
            continue
        if unique_id in keep_set:
            continue
        try:
            registry.async_remove(entry.entity_id)
            removed.append(entry.entity_id)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Could not remove %s: %s", getattr(entry, "entity_id", "?"), err)
    return removed

def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class HADispatchAutomations:
    """Keeps automations.yaml's managed entries in step with Dispatch.

    Polled on the coordinator cycle and unable to raise into it.
    """

    def __init__(self, hass: HomeAssistant, coordinator, clock=time.monotonic) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self._clock = clock
        self._store = Store(hass, AUTOMATION_STORAGE_VERSION, AUTOMATION_STORAGE_KEY)
        # The desired version last applied in full. Persisted.
        self._applied_version: Optional[str] = None
        self._applied_ids: List[str] = []
        # A write landed but the reload did not; owed on the next cycle.
        self._reload_owed = False
        self._unavailable = False
        # (version, state) of the last status the server took, and when.
        self._sent: Optional[Tuple[Optional[str], str]] = None
        self._sent_at: Optional[float] = None
        # The last status built, for anything that wants to show it.
        self.status: Optional[Dict[str, Any]] = None

    @property
    def available(self) -> bool:
        return not self._unavailable

    async def async_load(self) -> None:
        try:
            data = await self._store.async_load()
        except Exception as err:  # noqa: BLE001 - a corrupt file must not stop setup
            _LOGGER.warning("Could not read managed-automations state: %s", err)
            data = None
        if isinstance(data, dict):
            version = data.get("applied_version")
            self._applied_version = str(version) if version is not None else None
            ids = data.get("applied_ids")
            self._applied_ids = [str(i) for i in ids] if isinstance(ids, list) else []

    async def _async_save(self) -> None:
        await self._store.async_save(
            {"applied_version": self._applied_version, "applied_ids": self._applied_ids}
        )

    def _paths(self) -> Tuple[Path, Path]:
        return (
            Path(self.hass.config.path(AUTOMATIONS_FILENAME)),
            Path(self.hass.config.path("configuration.yaml")),
        )

    async def async_poll(self) -> None:
        """One cycle: fetch, reconcile, report. Never raises."""
        try:
            await self._async_poll()
        except Exception as err:  # noqa: BLE001 - metrics must keep flowing
            _LOGGER.error("Unexpected error syncing managed automations: %s", err)

    async def _async_poll(self) -> None:
        if self._unavailable:
            return
        api = getattr(self.coordinator, "api_client", None)
        installation_id = getattr(self.coordinator, "installation_id", None)
        if api is None or installation_id is None:
            return

        try:
            desired = await api.fetch_automations(installation_id)
        except AutomationsUnavailable:
            self._unavailable = True
            _LOGGER.info("This Dispatch server has no managed automations; not asking again")
            return
        except (aiohttp.ClientError, TimeoutError, KeyError, ValueError) as err:
            _LOGGER.debug("Could not fetch managed automations: %s", err)
            return

        version = desired.get("version") if isinstance(desired, dict) else None
        version = str(version) if version is not None else None
        automations = desired.get("automations") if isinstance(desired, dict) else None
        if version is None or not isinstance(automations, list):
            if self._report_due(version, AUTOMATION_STATE_FAILED):
                await self._async_report(self._status(
                    version, AUTOMATION_STATE_FAILED, "bad_payload", list(self._applied_ids), {}
                ))
            return

        accepted, rejected = sort_automations(automations)
        automations_path, _ = self._paths()

        if version == self._applied_version and not self._reload_owed:
            # Nothing to write, by rule: a homeowner's edit under the same
            # version stands until the version changes.
            if not self._report_due(version, AUTOMATION_STATE_APPLIED):
                return
            ids = await self.hass.async_add_executor_job(read_managed_ids, automations_path)
            status = self._status(version, AUTOMATION_STATE_APPLIED, None,
                                  ids if ids is not None else list(self._applied_ids), rejected)
            await self._async_report(status)
            return

        status = await self._async_apply(version, accepted, rejected)
        if self._report_due(version, status["state"]):
            await self._async_report(status)

    async def _async_granted(self, version: str) -> bool:
        """This client's own record of the grant, asked once more before a no.

        The re-ask is skipped once a refusal of this version has been
        reported, so a house without the grant is not asked twice a minute.
        """
        grant = getattr(self.coordinator, "enhanced_permissions", None)
        granted = bool(getattr(grant, "granted", False))
        if not granted and grant is not None and self._sent != (version, AUTOMATION_STATE_REFUSED):
            await grant.async_poll()
            granted = bool(getattr(grant, "granted", False))
        return granted

    async def _async_apply(
        self, version: str, accepted: List[Dict[str, Any]], rejected: Dict[str, str]
    ) -> Dict[str, Any]:
        automations_path, configuration_path = self._paths()

        if not await self._async_granted(version):
            _LOGGER.info("Not writing managed automations: enhanced permissions are not on")
            ids = await self.hass.async_add_executor_job(read_managed_ids, automations_path)
            return self._status(version, AUTOMATION_STATE_REFUSED, AUTOMATION_REASON_NO_GRANT,
                                ids or [], rejected)

        included = await self.hass.async_add_executor_job(
            automations_included, configuration_path
        )
        if not included:
            _LOGGER.warning(
                "Not writing managed automations: configuration.yaml does not "
                "include automations.yaml"
            )
            return self._status(version, AUTOMATION_STATE_UNSUPPORTED,
                                AUTOMATION_REASON_NO_INCLUDE, [], rejected)

        try:
            wrote, ids = await self.hass.async_add_executor_job(
                apply_automations_file, automations_path, accepted
            )
        except AutomationsFileError as err:
            _LOGGER.warning("Not writing managed automations: %s", err.code)
            return self._status(version, AUTOMATION_STATE_FAILED, err.code,
                                list(self._applied_ids), rejected)

        if wrote or self._reload_owed:
            try:
                await self.hass.services.async_call("automation", "reload", blocking=True)
            except Exception as err:  # noqa: BLE001 - reported, retried next cycle
                _LOGGER.warning("Managed automations written but not reloaded: %s", err)
                self._reload_owed = True
                return self._status(version, AUTOMATION_STATE_FAILED, "reload_failed",
                                    ids, rejected)
            self._reload_owed = False

        removed = prune_stale_entities(self.hass, ids)
        if removed:
            _LOGGER.info("Removed %d retired managed automation(s) from the registry: %s",
                         len(removed), removed)

        if rejected:
            _LOGGER.warning("Refused %d managed automation(s): %s", len(rejected), rejected)
        self._applied_version = version
        self._applied_ids = list(ids)
        await self._async_save()
        return self._status(version, AUTOMATION_STATE_APPLIED, None, ids, rejected)

    def _status(
        self, version: Optional[str], state: str, reason: Optional[str],
        applied: List[str], rejected: Dict[str, str],
    ) -> Dict[str, Any]:
        self.status = {
            "version": version,
            "state": state,
            "reason": reason,
            "applied": list(applied),
            "rejected": dict(rejected),
            "checked_at": _utc_now(),
        }
        return self.status

    def _report_due(self, version: Optional[str], state: str) -> bool:
        if self._sent != (version, state) or self._sent_at is None:
            return True
        return self._clock() - self._sent_at >= AUTOMATION_STATUS_REFRESH_SECONDS

    async def _async_report(self, status: Dict[str, Any]) -> None:
        try:
            await self.coordinator.api_client.report_automations_status(
                self.coordinator.installation_id, status
            )
        except AutomationsUnavailable:
            self._unavailable = True
            _LOGGER.info("This Dispatch server takes no automations status; not asking again")
            return
        except (aiohttp.ClientError, TimeoutError, KeyError, ValueError) as err:
            _LOGGER.debug("Could not report managed automations status: %s", err)
            return
        self._sent = (status["version"], status["state"])
        self._sent_at = self._clock()
