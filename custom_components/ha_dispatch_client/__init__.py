"""HA Dispatch Client integration."""
import logging
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import aiohttp_client
import voluptuous as vol
from homeassistant.helpers import config_validation as cv

from .const import (
    ACCESS_DECISION_DENY,
    ACCESS_DECISION_GRANT,
    DOMAIN,
    CONF_SERVER_URL,
    CONF_INSTALLATION_ID,
    CONF_ACCESS_TOKEN,
    RELEASE_KEY,
)
from .api_client import HADispatchApiClient
from .coordinator import HADispatchCoordinator
from .automations import HADispatchAutomations
from .backups import HADispatchBackups
from .catalog import HADispatchEntityCatalog
from .discovery import HADispatchDiscovery
from .floorplan import (
    HADispatchFloorplan,
    async_all_managers as async_all_floorplan_managers,
)
from .remote_access import (
    HADispatchRemoteAccess,
    async_all_managers,
    async_find_manager,
)
from .remote_ui import HADispatchRemoteUI
from .enhanced_permissions import (
    HADispatchEnhancedPermissions,
    async_all_managers as async_all_enhanced_managers,
)
from .updates import HADispatchUpdates
from .updater import ClientUpdater

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["binary_sensor", "sensor", "update"]

SERVICES = (
    "send_test_metrics",
    "trigger_alert",
    "force_update",
    "send_custom_metric",
    "submit_alert",
    "resolve_alert",
    "install_update",
    "respond_to_access_request",
    "revoke_access",
    "assign_floorplan_device",
    "rebuild_floorplan",
    "revoke_enhanced_permissions",
)

# Set once the pending-update record has been resolved, so a second config
# entry does not re-run the confirmation and report the same update twice.
# Kept out of hass.data[DOMAIN], which holds coordinators keyed by entry_id and
# is iterated as such by the service helpers and the teardown check.
UPDATE_CONFIRMED = f"{DOMAIN}_update_confirmed"

# Service schemas
SERVICE_SEND_TEST_METRICS_SCHEMA = vol.Schema({
    vol.Optional("cpu_load", default=75.0): cv.positive_float,
    vol.Optional("memory_used", default=85.0): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    vol.Optional("disk_free", default=15.0): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
})

SERVICE_TRIGGER_ALERT_SCHEMA = vol.Schema({
    vol.Required("alert_type", default="disk_low"): vol.In(["disk_low", "cpu_high", "memory_high", "all"]),
})

SERVICE_SEND_CUSTOM_METRIC_SCHEMA = vol.Schema({
    vol.Optional("cpu_load_1m"): cv.positive_float,
    vol.Optional("memory_used_percent"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    vol.Optional("disk_free_percent"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    vol.Optional("warnings"): cv.string,
})

SERVICE_SUBMIT_ALERT_SCHEMA = vol.Schema({
    vol.Required("severity"): vol.In(["info", "warning", "critical"]),
    vol.Required("type"): cv.string,
    vol.Required("title"): cv.string,
    vol.Required("message"): cv.string,
    vol.Optional("context"): dict,
    vol.Optional("resolved", default=False): cv.boolean,
})

SERVICE_RESOLVE_ALERT_SCHEMA = vol.Schema({
    vol.Required("type"): cv.string,
})

SERVICE_INSTALL_UPDATE_SCHEMA = vol.Schema({
    # Allows reinstalling the same version or going backwards. Off by default:
    # a downgrade is occasionally the right call during an incident, but never
    # something to do by accident.
    vol.Optional("force", default=False): cv.boolean,
})

SERVICE_RESPOND_TO_ACCESS_SCHEMA = vol.Schema({
    vol.Required("session_id"): vol.Any(cv.positive_int, cv.string),
    vol.Required("decision"): vol.In([ACCESS_DECISION_GRANT, ACCESS_DECISION_DENY]),
    vol.Optional("note"): cv.string,
})

SERVICE_REVOKE_ACCESS_SCHEMA = vol.Schema({
    # Omitted means every live session, which is what somebody who wants this
    # to stop actually means.
    vol.Optional("session_id"): vol.Any(cv.positive_int, cv.string),
    vol.Optional("note"): cv.string,
})

SERVICE_ASSIGN_FLOORPLAN_DEVICE_SCHEMA = vol.Schema({
    # ha_map.json's own device slug (e.g. thermostat.great_room.01), which is
    # the pipeline's invented identifier and NOT a Home Assistant entity id.
    # Keyed on it because it is the one thing a redeploy cannot change.
    vol.Required("device"): cv.string,
    vol.Optional("room"): cv.string,
    vol.Optional("floor_key"): cv.string,
    # A real entity id this time: the installer naming what the device
    # actually is, which outranks every matching rule in floorplan.py.
    vol.Optional("entity_id"): cv.entity_id,
    # Puts the device back under the automatic matcher.
    vol.Optional("clear", default=False): cv.boolean,
})


def get_coordinator_for_service(hass: HomeAssistant) -> HADispatchCoordinator | None:
    """Get the first available coordinator for service calls."""
    coordinators = hass.data.get(DOMAIN, {})
    if not coordinators:
        _LOGGER.error("No HA Dispatch installations configured")
        return None
    
    # Get the first coordinator
    entry_id = next(iter(coordinators))
    return coordinators[entry_id]


def setup_services(hass: HomeAssistant):
    """Set up services for HA Dispatch Client (called once)."""
    
    # Check if services are already registered
    if hass.services.has_service(DOMAIN, "send_test_metrics"):
        _LOGGER.debug("Services already registered, skipping")
        return


    async def handle_send_test_metrics(call: ServiceCall):
        """Handle send_test_metrics service call."""
        coordinator = get_coordinator_for_service(hass)
        if not coordinator:
            return
        
        cpu_load = call.data.get("cpu_load", 75.0)
        memory_used = call.data.get("memory_used", 85.0)
        disk_free = call.data.get("disk_free", 15.0)
        
        metrics = {
            "cpu_load_1m": round(cpu_load / 100, 2),
            "cpu_load_5m": round(cpu_load / 100, 2),
            "cpu_load_15m": round(cpu_load / 100, 2),
            "memory_used_percent": round(memory_used, 2),
            "memory_used_mb": round(memory_used * 80, 2),
            "disk_used_percent": round(100 - disk_free, 2),
            "disk_free_percent": round(disk_free, 2),
            "disk_free_mb": int(disk_free * 100),
            "uptime_seconds": 3600,
            "warnings": [],
        }
        
        _LOGGER.info("Sending test metrics: CPU=%.1f%%, Memory=%.1f%%, Disk Free=%.1f%%", 
                     cpu_load, memory_used, disk_free)
        
        await coordinator.api_client.submit_metrics(
            coordinator.installation_id,
            metrics
        )
        _LOGGER.info("Test metrics sent successfully")
    
    async def handle_trigger_alert(call: ServiceCall):
        """Handle trigger_alert service call - uses Alert API directly."""
        coordinator = get_coordinator_for_service(hass)
        if not coordinator:
            return
        
        alert_type = call.data.get("alert_type", "disk_low")
        
        # Define alert templates
        alerts_config = {
            "disk_low": {
                "severity": "warning",
                "type": "low_disk_space",
                "title": "Low Disk Space",
                "message": "Disk space is critically low at 5%",
                "context": {"disk_free_percent": 5.0, "disk_used_percent": 95.0},
            },
            "cpu_high": {
                "severity": "warning",
                "type": "high_cpu_load",
                "title": "High CPU Load",
                "message": "CPU load is critically high at 850%",
                "context": {"cpu_load_1m": 8.5, "cpu_cores": 1},
            },
            "memory_high": {
                "severity": "critical",
                "type": "high_memory_usage",
                "title": "High Memory Usage",
                "message": "Memory usage is critically high at 95%",
                "context": {"memory_used_percent": 95.0},
            },
        }
        
        if alert_type == "all":
            # Submit all alerts in batch
            alerts = [alerts_config["disk_low"], alerts_config["cpu_high"], alerts_config["memory_high"]]
            _LOGGER.info("Triggering ALL alerts via batch submission")
            result = await coordinator.api_client.submit_alerts_batch(
                coordinator.installation_id,
                alerts
            )
            _LOGGER.warning(
                "All alerts triggered! Processed %s alerts. Check server.",
                result.get("processed_count")
            )
        else:
            # Submit single alert
            alert_config = alerts_config.get(alert_type)
            if not alert_config:
                _LOGGER.error("Unknown alert type: %s", alert_type)
                return
            
            _LOGGER.info("Triggering %s alert", alert_type.upper())
            result = await coordinator.api_client.submit_alert(
                coordinator.installation_id,
                severity=alert_config["severity"],
                alert_type=alert_config["type"],
                title=alert_config["title"],
                message=alert_config["message"],
                context=alert_config["context"],
            )
            _LOGGER.warning(
                "Alert triggered! ID=%s, Action=%s. Check server.",
                result.get("alert_id"),
                result.get("action")
            )
    
    async def handle_force_update(call: ServiceCall):
        """Handle force_update service call."""
        coordinator = get_coordinator_for_service(hass)
        if not coordinator:
            return
        
        _LOGGER.info("Forcing immediate coordinator update")
        await coordinator.async_request_refresh()
        _LOGGER.info("Coordinator update completed")
    
    async def handle_send_custom_metric(call: ServiceCall):
        """Handle send_custom_metric service call."""
        coordinator = get_coordinator_for_service(hass)
        if not coordinator:
            return
        
        metrics = {}
        
        if "cpu_load_1m" in call.data:
            metrics["cpu_load_1m"] = call.data["cpu_load_1m"]
        if "memory_used_percent" in call.data:
            metrics["memory_used_percent"] = call.data["memory_used_percent"]
        if "disk_free_percent" in call.data:
            metrics["disk_free_percent"] = call.data["disk_free_percent"]
        if "warnings" in call.data:
            warnings_str = call.data["warnings"]
            metrics["warnings"] = [w.strip() for w in warnings_str.split(",") if w.strip()]
        
        _LOGGER.info("Sending custom metrics: %s", metrics)
        await coordinator.api_client.submit_metrics(
            coordinator.installation_id,
            metrics
        )
        _LOGGER.info("Custom metrics sent successfully")
    
    async def handle_submit_alert(call: ServiceCall):
        """Handle submit_alert service call."""
        coordinator = get_coordinator_for_service(hass)
        if not coordinator:
            return
        
        _LOGGER.info(
            "Submitting alert: type=%s, severity=%s, title=%s",
            call.data["type"],
            call.data["severity"],
            call.data["title"]
        )
        
        result = await coordinator.api_client.submit_alert(
            coordinator.installation_id,
            severity=call.data["severity"],
            alert_type=call.data["type"],
            title=call.data["title"],
            message=call.data["message"],
            context=call.data.get("context"),
            resolved=call.data.get("resolved", False),
        )
        
        _LOGGER.info(
            "Alert submitted successfully: id=%s, action=%s",
            result.get("alert_id"),
            result.get("action")
        )
    
    async def handle_resolve_alert(call: ServiceCall):
        """Handle resolve_alert service call."""
        coordinator = get_coordinator_for_service(hass)
        if not coordinator:
            return
        
        alert_type = call.data["type"]
        _LOGGER.info("Resolving alerts of type: %s", alert_type)
        
        result = await coordinator.api_client.resolve_alert(
            coordinator.installation_id,
            alert_type=alert_type,
        )
        
        resolved_count = result.get("resolved_count", 0)
        if resolved_count > 0:
            _LOGGER.info("Resolved %s alert(s) of type: %s", resolved_count, alert_type)
        else:
            _LOGGER.info("No unresolved alerts found for type: %s", alert_type)
    
    async def handle_install_update(call: ServiceCall):
        """Handle install_update service call."""
        coordinator = get_coordinator_for_service(hass)
        if not coordinator:
            return

        if coordinator.updater is None:
            _LOGGER.error("Self-update is unavailable on this installation")
            return

        # Refresh first: the release payload rides on the status response, so
        # this both picks up a release offered since the last poll and avoids
        # acting on a stale one.
        await coordinator.async_request_refresh()

        release = (coordinator.data or {}).get(RELEASE_KEY)
        if not release:
            _LOGGER.warning("The server is not offering an update for this installation")
            return

        _LOGGER.info("Installing client update %s on request", release.get("version"))
        await coordinator.updater.async_install(
            release, force=call.data.get("force", False)
        )

    async def _async_responder(call: ServiceCall) -> str | None:
        """Name the Home Assistant user behind a service call.

        A service call carries the calling user's id, so unlike the Repairs
        dialog this can reliably tell the audit receipt who agreed instead of
        leaving it to say "somebody".
        """
        user_id = getattr(call.context, "user_id", None)
        if not user_id:
            return None
        try:
            user = await hass.auth.async_get_user(user_id)
        except (AttributeError, KeyError, TypeError, ValueError):
            return None
        return getattr(user, "name", None)

    async def handle_respond_to_access_request(call: ServiceCall):
        """Handle respond_to_access_request service call."""
        session_id = call.data["session_id"]
        manager = async_find_manager(hass, session_id)
        if manager is None:
            _LOGGER.error("No HA Dispatch installations configured")
            return

        decision = call.data["decision"]
        _LOGGER.info("Answering access request %s with %s", session_id, decision)
        await manager.async_respond(
            session_id,
            decision,
            note=call.data.get("note"),
            responder=await _async_responder(call),
        )

    async def handle_revoke_access(call: ServiceCall):
        """Handle revoke_access service call."""
        session_id = call.data.get("session_id")
        note = call.data.get("note")

        # No session named means end everything, which with more than one
        # installation configured has to mean everything everywhere.
        managers = (
            [async_find_manager(hass, session_id)]
            if session_id is not None
            else async_all_managers(hass)
        )
        managers = [manager for manager in managers if manager is not None]

        if not managers:
            _LOGGER.error("No HA Dispatch installations configured")
            return

        closed = 0
        for manager in managers:
            closed += await manager.async_revoke(session_id, note=note)
        _LOGGER.info("Closed %s remote access session(s)", closed)

    async def handle_rebuild_floorplan(call: ServiceCall):
        """Handle rebuild_floorplan service call.

        Redraw the Home 3D dashboard from the plan assets already sitting in
        /config/www/ha_dispatch/floorplan/, with no round trip to Dispatch.

        What it is for: the client has been updated and the dashboard it wrote
        last time is the one the OLD client drew. Nothing on the server has
        changed, the house's plan has not changed, and re-running a whole
        deploy to pick up a new card -- or a new way of naming rooms -- means
        waking up the server side and spending a consent on a change the house
        already has every byte of.

        Until now this only happened as a side effect of correcting a device's
        room, which meant the only way to redraw was to pretend to move
        something. A deploy path should not depend on a side effect.
        """
        managers = async_all_floorplan_managers(hass)
        if not managers:
            _LOGGER.error("No HA Dispatch installations configured")
            return

        rebuilt = 0
        for manager in managers:
            if await manager.async_reapply():
                rebuilt += 1

        if not rebuilt:
            # async_reapply has already said why at WARNING -- no assets on
            # disk is much the likeliest, and it means this installation has
            # never had a plan deployed to it.
            _LOGGER.warning(
                "No Home 3D dashboard was rebuilt; there is nothing deployed "
                "to rebuild from"
            )
        else:
            _LOGGER.info("Rebuilt the Home 3D dashboard for %d installation(s)", rebuilt)

    async def handle_assign_floorplan_device(call: ServiceCall):
        """Handle assign_floorplan_device service call.

        The automatic placement is weak until there is a definitive inventory
        per project, so an installer standing in the house is the best source
        of truth available. This records what they say and redraws the plan
        straight away; floorplan.py persists it and re-applies it on top of
        every later redeploy's freshly downloaded manifests.
        """
        managers = async_all_floorplan_managers(hass)
        if not managers:
            _LOGGER.error("No HA Dispatch installations configured")
            return

        slug = call.data["device"]
        if call.data.get("clear"):
            cleared = sum(
                [await manager.async_clear_override(slug) for manager in managers]
            )
            if not cleared:
                _LOGGER.warning("No floorplan correction was recorded for %s", slug)
        else:
            room = call.data.get("room")
            floor_key = call.data.get("floor_key")
            entity_id = call.data.get("entity_id")
            if room is None and floor_key is None and entity_id is None:
                _LOGGER.error(
                    "Nothing to assign for %s: name a room, a floor or an entity, "
                    "or pass clear to forget the correction",
                    slug,
                )
                return
            for manager in managers:
                await manager.async_set_override(
                    slug, room=room, floor_key=floor_key, bound_entity=entity_id
                )

        # Redraw now rather than at the next deploy: the installer is
        # standing at the tablet and has to see whether they got it right.
        for manager in managers:
            await manager.async_reapply()

    async def handle_revoke_enhanced_permissions(call: ServiceCall):
        """Handle revoke_enhanced_permissions service call.

        The homeowner's off-switch for hands-off configuration, from inside
        their own Home Assistant. Every configured installation, because
        somebody who wants this off means off.
        """
        managers = async_all_enhanced_managers(hass)
        if not managers:
            _LOGGER.error("No HA Dispatch installations configured")
            return

        turned_off = 0
        for manager in managers:
            if await manager.async_revoke():
                turned_off += 1
        _LOGGER.info(
            "Turned hands-off configuration off for %d installation(s)", turned_off
        )

    # Register all services
    hass.services.async_register(
        DOMAIN,
        "send_test_metrics",
        handle_send_test_metrics,
        schema=SERVICE_SEND_TEST_METRICS_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "trigger_alert",
        handle_trigger_alert,
        schema=SERVICE_TRIGGER_ALERT_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "force_update",
        handle_force_update
    )
    hass.services.async_register(
        DOMAIN,
        "send_custom_metric",
        handle_send_custom_metric,
        schema=SERVICE_SEND_CUSTOM_METRIC_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "submit_alert",
        handle_submit_alert,
        schema=SERVICE_SUBMIT_ALERT_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "resolve_alert",
        handle_resolve_alert,
        schema=SERVICE_RESOLVE_ALERT_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "install_update",
        handle_install_update,
        schema=SERVICE_INSTALL_UPDATE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "respond_to_access_request",
        handle_respond_to_access_request,
        schema=SERVICE_RESPOND_TO_ACCESS_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "revoke_access",
        handle_revoke_access,
        schema=SERVICE_REVOKE_ACCESS_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "assign_floorplan_device",
        handle_assign_floorplan_device,
        schema=SERVICE_ASSIGN_FLOORPLAN_DEVICE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "rebuild_floorplan",
        handle_rebuild_floorplan,
    )
    hass.services.async_register(
        DOMAIN,
        "revoke_enhanced_permissions",
        handle_revoke_enhanced_permissions,
    )

    _LOGGER.info("HA Dispatch Client services registered successfully")


def teardown_services(hass: HomeAssistant):
    """Remove services when last config entry is unloaded."""
    # Only remove services if no more coordinators exist
    if not hass.data.get(DOMAIN):
        for service in SERVICES:
            hass.services.async_remove(DOMAIN, service)
        _LOGGER.info("HA Dispatch Client services unregistered")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up HA Dispatch Client from a config entry."""
    # Create API client
    session = aiohttp_client.async_get_clientsession(hass)
    api_client = HADispatchApiClient(
        session=session,
        server_url=entry.data[CONF_SERVER_URL],
        token=entry.data[CONF_ACCESS_TOKEN],
    )

    # Create coordinator
    coordinator = HADispatchCoordinator(
        hass=hass,
        api_client=api_client,
        installation_id=entry.data[CONF_INSTALLATION_ID],
        # Lets the coordinator persist a new token if it has to re-enrol.
        entry=entry,
    )

    # Wire up self-update before the first refresh, so the very first status
    # report already carries the version actually on disk.
    updater = ClientUpdater(hass, coordinator)
    coordinator.updater = updater
    coordinator.client_version = await updater.async_installed_version()

    # Resolve any update left pending by a previous run. Done before the first
    # refresh so a failed update is reported even if the server is unreachable
    # later in setup, and only once no matter how many entries are configured.
    if not hass.data.get(UPDATE_CONFIRMED):
        hass.data[UPDATE_CONFIRMED] = True
        await updater.async_confirm_pending()
        # HACS, if it installed this integration, last recorded whatever
        # version it downloaded; every self-update since has moved the files
        # without telling it. Said once per start-up, never raises.
        await updater.async_sync_hacs(coordinator.client_version)

    # Consent-gated remote access. Wired before the first refresh so the very
    # first poll already surfaces anything waiting, and loaded first so a
    # session the customer granted before a restart keeps working.
    remote_access = HADispatchRemoteAccess(hass, coordinator)
    coordinator.remote_access = remote_access
    await remote_access.async_load()

    # Consent-gated remote updates. Loaded before the first refresh so an update
    # left pending by a restart -- a Core or OS update reboots the box mid-run --
    # is confirmed from what is now installed before anything else happens.
    updates = HADispatchUpdates(hass, coordinator)
    coordinator.updates = updates
    await updates.async_load()

    # Floorplan deploy: a technician's uploaded floor plan, rendered
    # server-side into a GLB model and backplate renders, turned here into a
    # "Home 3D" Lovelace dashboard. Same cadence as remote access and remote
    # updates above, and just as unable to raise.
    floorplan = HADispatchFloorplan(hass, coordinator)
    coordinator.floorplan = floorplan
    coordinator.entity_catalog = HADispatchEntityCatalog(hass, coordinator)
    # What Home Assistant found on the network but nobody set up. Report
    # only: nothing here starts or answers a config flow.
    coordinator.discovery = HADispatchDiscovery(hass, coordinator)
    # The installer's own room/entity corrections, read before the first poll
    # so a deploy arriving immediately already has them to lay over the new
    # manifests rather than placing everything from the estimate alone.
    await floorplan.async_load()

    # Backup reporting: this installation's own backups, so the server can
    # notice a schedule that stopped or an archive that shrank.
    coordinator.backups = HADispatchBackups(hass, coordinator)

    # Remote UI: the homeowner's own way in through the Dispatch relay. Off
    # unless this house has been given its files; dials out and holds the
    # connection otherwise. Nothing of ours is in that path -- see remote_ui.py.
    remote_ui = HADispatchRemoteUI(hass, coordinator)
    coordinator.remote_ui = remote_ui
    await remote_ui.async_load()

    # Enhanced permissions: when an installer turns hands-off configuration on
    # for the homeowner, the homeowner is told here, once per grant, with the
    # way to turn it off. Loaded first so a restart does not tell them twice.
    enhanced_permissions = HADispatchEnhancedPermissions(hass, coordinator)
    coordinator.enhanced_permissions = enhanced_permissions
    await enhanced_permissions.async_load()

    # Managed automations: Dispatch's templates, written into the house's own
    # automations.yaml -- only under the grant, only ids ha_dispatch_*, and
    # only what the local refusal policy lets through. Loaded first so a
    # restart is not taken for a new version.
    automations = HADispatchAutomations(hass, coordinator)
    coordinator.automations = automations
    await automations.async_load()

    # Fetch initial data
    await coordinator.async_config_entry_first_refresh()

    # Store coordinator
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    # Set up services ONCE (singleton pattern like meross_lan)
    # This will only register if not already registered
    setup_services(hass)

    # Forward to platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    # Unload platforms
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    # Remove coordinator
    if unload_ok:
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)

        # Stop the tunnel. Live sessions stay on disk and stay granted -- an
        # integration reload is not the customer withdrawing consent.
        if getattr(coordinator, "remote_access", None) is not None:
            await coordinator.remote_access.async_unload()

        if getattr(coordinator, "backups", None) is not None:
            coordinator.backups.async_unload()

        # Hang up the Remote UI. The files stay: a reload is not the homeowner
        # turning their own access off.
        if getattr(coordinator, "remote_ui", None) is not None:
            await coordinator.remote_ui.async_unload()

        # If this was the last coordinator, remove services
        teardown_services(hass)

    return unload_ok

