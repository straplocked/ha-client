"""Devices the estimate never listed: the house's device list, and placing one
of them in a room.

A showroom's TVs and a Hue lamp are in Home Assistant and in no estimate line,
so the room editor on Dispatch has to be offered the house's own devices, and
one dragged into a room has to reach the wall panel. The promises:

- the list is the house's controls, not its diagnostics, and it is sent when
  it changes -- not on every 60 s poll;
- a 404 for the list costs the list, never the floor plan deploys;
- an "added:<entity id>" correction places that entity in its room, rides the
  same redeploy rules as any correction, and is reported as added;
- one naming a room the plan does not have is dropped and reported, not
  placed somewhere else.
"""
import asyncio
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))

from test_enhanced_permissions import FakeResponse, client_for  # noqa: E402
from test_floorplan import (  # noqa: E402
    ASSETS,
    HA_MAP,
    HOTSPOTS,
    FakeApi,
    FakeArea,
    FakeDevice,
    FakeHass,
    FakeRegistry,
    FakeRegistryEntry,
    FakeState,
    _install_registries,
    _job,
    _load,
    _manager,
    _placed,
    _deployed_card,
    _run,
)

api_client = _load("api_client")
catalog_mod = _load("catalog")
const = _load("const")
floorplan_mod = _load("floorplan")


class _States:
    """FakeStates plus get(), which the added-device path reads a name from."""

    def __init__(self, states):
        self._states = list(states)

    def async_all(self, domain=None):
        if domain is None:
            return list(self._states)
        return [s for s in self._states if s.entity_id.split(".", 1)[0] == domain]

    def get(self, entity_id):
        for state in self._states:
            if state.entity_id == entity_id:
                return state
        return None


def _hass(states, base_dir="."):
    hass = FakeHass(base_dir, states=[])
    hass.states = _States(states)
    return hass


TV = FakeState("media_player.showroom_tv_1", "Showroom TV 1", device_class="tv")
HUE = FakeState("light.hue_go", "Hue Go", supported_color_modes=["xy", "color_temp"])

ADDED_TV = {
    "added:media_player.showroom_tv_1": {
        "room": "Kitchen", "floor_key": "Floor_1",
        "bound_entity": "media_player.showroom_tv_1",
    },
}


class PlanAddedDevicesTest(unittest.TestCase):
    def test_an_added_entity_is_placed_in_its_room_and_marked_added(self):
        hass = _hass([TV])
        devices, dropped = floorplan_mod.async_plan_devices(hass, HA_MAP, HOTSPOTS, ADDED_TV)
        self.assertEqual(dropped, [])
        added = [d for d in devices if d["entity"].startswith("added:")]
        self.assertEqual(len(added), 1)
        device = added[0]
        self.assertEqual(device["room"], "Kitchen")
        self.assertEqual(device["floor_key"], "Floor_1")
        self.assertEqual(device["domain"], "media_player")
        self.assertEqual(device["label"], "Showroom TV 1")
        plan = device["_ha_dispatch_plan"]
        self.assertEqual(plan["bound"], "media_player.showroom_tv_1")
        self.assertIsNone(plan["matched"])
        self.assertEqual(plan["via"], "added")
        self.assertEqual(plan["reason"], "override_entity")
        self.assertEqual(plan["icon"], "mdi:television")

    def test_the_entity_comes_from_the_slug_when_no_pin_is_sent(self):
        hass = _hass([HUE])
        overrides = {"added:light.hue_go": {"room": "den", "floor_key": None, "bound_entity": None}}
        devices, dropped = floorplan_mod.async_plan_devices(hass, HA_MAP, HOTSPOTS, overrides)
        self.assertEqual(dropped, [])
        device = [d for d in devices if d["entity"] == "added:light.hue_go"][0]
        self.assertEqual(device["_ha_dispatch_plan"]["bound"], "light.hue_go")
        # Spelled as the plan spells it, not as it was typed.
        self.assertEqual(device["room"], "Den")

    def test_an_entity_home_assistant_has_not_loaded_yet_is_still_placed(self):
        # A deploy can land while an integration is still starting; the card
        # says "not found" rather than the device silently vanishing.
        hass = _hass([])
        devices, dropped = floorplan_mod.async_plan_devices(hass, HA_MAP, HOTSPOTS, ADDED_TV)
        self.assertEqual(dropped, [])
        device = [d for d in devices if d["entity"].startswith("added:")][0]
        self.assertEqual(device["label"], "media_player.showroom_tv_1")

    def test_a_room_the_plan_does_not_have_drops_it_and_says_so(self):
        hass = _hass([TV])
        overrides = {"added:media_player.showroom_tv_1": {
            "room": "Wine Cellar", "floor_key": None, "bound_entity": None}}
        devices, dropped = floorplan_mod.async_plan_devices(hass, HA_MAP, HOTSPOTS, overrides)
        self.assertFalse([d for d in devices if d["entity"].startswith("added:")])
        self.assertEqual(
            [(d["entity"], d["why"]) for d in dropped],
            [("added:media_player.showroom_tv_1", "unknown_room")],
        )

    def test_a_slug_naming_no_entity_is_dropped(self):
        hass = _hass([TV])
        overrides = {"added:not an entity": {"room": "Den", "floor_key": None, "bound_entity": None}}
        devices, dropped = floorplan_mod.async_plan_devices(hass, HA_MAP, HOTSPOTS, overrides)
        self.assertFalse([d for d in devices if d["entity"].startswith("added:")])
        self.assertEqual([d["why"] for d in dropped], ["unknown_device"])

    def test_an_ordinary_unknown_slug_is_still_dropped_as_before(self):
        hass = _hass([TV])
        overrides = {"tv.showroom.01": {"room": "Den", "floor_key": None, "bound_entity": None}}
        _, dropped = floorplan_mod.async_plan_devices(hass, HA_MAP, HOTSPOTS, overrides)
        self.assertEqual([d["why"] for d in dropped], ["unknown_device"])


class AddedDeviceDeployTest(unittest.TestCase):
    def test_dispatch_adds_a_tv_and_a_later_deploy_takes_it_away(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = FakeApi(assets=ASSETS)
            manager, hass = _manager(api, tmp)
            hass.states = _States([TV])

            _run(manager._async_run(_job(job_id=1, corrections=ADDED_TV)))
            self.assertEqual(_placed(manager).get("media_player.showroom_tv_1"), "Kitchen")
            kitchen = [r for r in _deployed_card(manager)["rooms"] if r["name"] == "Kitchen"][0]
            tv = [e for e in kitchen["entities"] if e["entity"] == "media_player.showroom_tv_1"][0]
            self.assertEqual(tv["icon"], "mdi:television")
            # No estimate line to quote, so the card shows the entity's own name.
            self.assertNotIn("name", tv)

            record = [d for d in api.reports[-1]["devices"]
                      if d["entity"] == "added:media_player.showroom_tv_1"][0]
            self.assertEqual(record["bound"], "media_player.showroom_tv_1")
            self.assertEqual(record["via"], "added")

            # The technician took it out of the room on Dispatch: the next
            # deploy's map no longer names it, and it is gone from the panel.
            _run(manager._async_run(_job(job_id=2, corrections={})))
            self.assertNotIn("media_player.showroom_tv_1", _placed(manager))


class CatalogTest(unittest.TestCase):
    def _registry(self):
        return FakeRegistry(
            entities=[
                _entry("media_player.showroom_tv_1", platform="webostv", device_id="d1"),
                _entry("light.hue_go", platform="hue", device_id="d2", area_id="a1"),
                _entry("light.hue_showroom", platform="hue"),
                _entry("switch.hidden_plug", platform="tplink", hidden_by="user"),
                _entry("switch.led_indicator", platform="tplink", entity_category="config"),
                _entry("sensor.ha_dispatch_status", platform="ha_dispatch_client"),
            ],
            devices={"d1": _device("LG", "OLED65C3"), "d2": _device("Signify", "Hue Go")},
            areas={"a1": FakeArea("Showroom")},
        )

    def _states(self):
        return [
            TV,
            HUE,
            FakeState("light.hue_showroom", "Showroom", is_hue_group=True),
            FakeState("switch.hidden_plug", "Plug"),
            FakeState("switch.led_indicator", "LED"),
            FakeState("sensor.ha_dispatch_status", "Status"),
            FakeState("sensor.showroom_temperature", "Temp", device_class="temperature"),
            FakeState("sensor.wifi_signal", "Wifi", device_class="signal_strength"),
            FakeState("scene.showroom_bright", "Bright"),
            FakeState("person.owner", "Owner"),
        ]

    def test_the_list_is_the_houses_controls_and_not_its_diagnostics(self):
        undo = _install_registries(self._registry())
        try:
            entities, truncated = catalog_mod.collect_entity_catalog(_hass(self._states()))
        finally:
            undo()
        self.assertFalse(truncated)
        self.assertEqual(
            [e["entity_id"] for e in entities],
            ["light.hue_go", "light.hue_showroom", "media_player.showroom_tv_1",
             "scene.showroom_bright", "sensor.showroom_temperature"],
        )
        by_id = {e["entity_id"]: e for e in entities}
        tv = by_id["media_player.showroom_tv_1"]
        self.assertEqual(
            (tv["platform"], tv["manufacturer"], tv["model"], tv["device_class"]),
            ("webostv", "LG", "OLED65C3", "tv"),
        )
        self.assertEqual(by_id["light.hue_go"]["area"], "Showroom")
        self.assertTrue(by_id["light.hue_showroom"]["group"])
        self.assertFalse(by_id["light.hue_go"]["group"])

    def test_without_registries_the_states_still_make_a_list(self):
        entities, _ = catalog_mod.collect_entity_catalog(_hass([TV, HUE]))
        self.assertEqual([e["entity_id"] for e in entities],
                         ["light.hue_go", "media_player.showroom_tv_1"])
        self.assertIsNone(entities[0]["platform"])

    def test_a_huge_house_is_cut_and_says_so(self):
        states = [FakeState(f"light.l{i:05d}") for i in range(const.FLOORPLAN_CATALOG_LIMIT + 5)]
        entities, truncated = catalog_mod.collect_entity_catalog(_hass(states))
        self.assertTrue(truncated)
        self.assertEqual(len(entities), const.FLOORPLAN_CATALOG_LIMIT)


class _CatalogApi:
    def __init__(self, error=None):
        self.sent = []
        self.error = error

    async def report_entity_catalog(self, installation_id, entities, truncated=False, digest=None):
        if self.error is not None:
            raise self.error
        self.sent.append((installation_id, [e["entity_id"] for e in entities], truncated, digest))


class _Coordinator:
    def __init__(self, api):
        self.api_client = api
        self.installation_id = "inst-1"


class CatalogCadenceTest(unittest.TestCase):
    def _reporter(self, states, api):
        self.now = 1000.0
        hass = _hass(states)
        reporter = catalog_mod.HADispatchEntityCatalog(
            hass, _Coordinator(api), clock=lambda: self.now
        )
        return reporter, hass

    def test_an_unchanged_list_is_not_sent_on_every_poll(self):
        api = _CatalogApi()
        reporter, _ = self._reporter([TV], api)
        _run(reporter.async_tick())
        _run(reporter.async_tick())
        self.now += 60
        _run(reporter.async_tick())
        self.assertEqual(len(api.sent), 1)

    def test_a_change_is_sent_at_once(self):
        api = _CatalogApi()
        reporter, hass = self._reporter([TV], api)
        _run(reporter.async_tick())
        hass.states = _States([TV, HUE])
        _run(reporter.async_tick())
        self.assertEqual(api.sent[-1][1], ["light.hue_go", "media_player.showroom_tv_1"])

    def test_it_is_sent_again_after_the_refresh_interval(self):
        api = _CatalogApi()
        reporter, _ = self._reporter([TV], api)
        _run(reporter.async_tick())
        self.now += const.FLOORPLAN_CATALOG_REFRESH_SECONDS + 1
        _run(reporter.async_tick())
        self.assertEqual(len(api.sent), 2)

    def test_a_server_without_the_list_is_asked_once(self):
        api = _CatalogApi(error=api_client.EntityCatalogUnavailable("404"))
        reporter, _ = self._reporter([TV], api)
        _run(reporter.async_tick())
        self.assertFalse(reporter.available)
        api.error = None
        _run(reporter.async_tick())
        self.assertEqual(api.sent, [])

    def test_a_failed_send_is_tried_again_next_poll(self):
        import aiohttp

        api = _CatalogApi(error=aiohttp.ClientError("down"))
        reporter, _ = self._reporter([TV], api)
        _run(reporter.async_tick())
        api.error = None
        _run(reporter.async_tick())
        self.assertEqual(len(api.sent), 1)

    def test_nothing_it_raises_reaches_the_poll(self):
        api = _CatalogApi(error=RuntimeError("boom"))
        reporter, _ = self._reporter([TV], api)
        _run(reporter.async_tick())  # does not raise


class CatalogWireTest(unittest.TestCase):
    def test_a_404_is_the_lists_alone_and_never_the_floor_plans(self):
        client, _ = client_for(FakeResponse(404))
        with self.assertRaises(api_client.EntityCatalogUnavailable) as caught:
            asyncio.run(client.report_entity_catalog(7, []))
        self.assertNotIsInstance(caught.exception, api_client.FloorplanUnavailable)
        self.assertNotIsInstance(caught.exception, api_client.InstallationGoneError)

    def test_the_path_and_body_are_the_contract(self):
        client, session = client_for(FakeResponse(204))
        asyncio.run(client.report_entity_catalog(
            7, [{"entity_id": "light.a"}], truncated=True, digest="abc"))
        method, url, body, _ = session.calls[0]
        self.assertEqual(method, "POST")
        self.assertEqual(
            url, "https://app.hadispatch.app/api/v1/installations/7/floorplan/entities"
        )
        self.assertEqual(body, {"entities": [{"entity_id": "light.a"}],
                                "truncated": True, "digest": "abc"})


class CardControlsTest(unittest.TestCase):
    """What the suite can say about the card's new rows -- as strings on the
    shipped file, the same way the rest of the card is held. Whether they
    draw and click correctly was checked in a real browser."""

    @staticmethod
    def _source():
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "custom_components", "ha_dispatch_client", "www", "ayvra-room-plan.js",
        )
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_a_tv_gets_its_controls_only_when_it_supports_them(self):
        source = self._source()
        # Home Assistant's own MediaPlayerEntityFeature values.
        for name, bit in (("TURN_ON", 128), ("TURN_OFF", 256), ("VOLUME_SET", 4),
                          ("VOLUME_MUTE", 8), ("VOLUME_STEP", 1024),
                          ("SELECT_SOURCE", 2048), ("PLAY", 16384), ("PAUSE", 1)):
            self.assertIn(f"{name}: {bit},", source)
        for service in ('"turn_off"', '"turn_on"', '"volume_up"', '"volume_down"',
                        '"volume_set"', '"volume_mute"', '"select_source"',
                        '"media_play_pause"'):
            self.assertIn(service, source)

    def test_a_light_offers_what_its_colour_modes_say(self):
        source = self._source()
        self.assertIn("brightness_pct", source)
        self.assertIn("color_temp_kelvin", source)
        self.assertIn("hs_color: [hue, 100]", source)
        self.assertIn("supported_color_modes", source)

    def test_a_scene_is_activated_not_toggled(self):
        source = self._source()
        self.assertIn('const ACTIVATE_DOMAINS = new Set(["scene"]);', source)
        self.assertNotIn('"scene",\n', source.split("const TOGGLE_DOMAINS", 1)[1].split("]);", 1)[0])

    def test_a_swatch_is_painted_on_the_element_never_in_the_stylesheet(self):
        # The swatch shows the colour the light will turn -- data, not theme --
        # so it is the one colour set inline; STYLES stays all theme variables
        # (held by RoomPlanCardTest's own colour test).
        source = self._source()
        self.assertIn("swatch.style.background = `hsl(${hue}, 90%, 55%)`;", source)
        styles = source.split("const STYLES = `", 1)[1].split("\n`;", 1)[0]
        self.assertNotIn("hsl(", styles)

    def test_a_slider_commits_on_release_and_is_not_snatched_back(self):
        source = self._source()
        self.assertIn('input.addEventListener("change", () => {', source)
        self.assertIn('record.holding !== "brightness"', source)
        self.assertIn('record.holding !== "warmth"', source)


def _entry(entity_id, platform=None, device_id=None, area_id=None,
           hidden_by=None, entity_category=None):
    entry = FakeRegistryEntry(entity_id, area_id=area_id, device_id=device_id)
    entry.platform = platform
    entry.hidden_by = hidden_by
    entry.disabled_by = None
    entry.entity_category = entity_category
    return entry


def _device(manufacturer, model):
    device = FakeDevice(None)
    device.manufacturer = manufacturer
    device.model = model
    return device


if __name__ == "__main__":
    unittest.main()
