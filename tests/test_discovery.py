"""What Home Assistant discovered but nobody set up -- the report to Dispatch.

The promises:

- only what Home Assistant found by itself is reported; a flow a person
  started (user, reauth, reconfigure) never is;
- an entry someone pressed Ignore on is reported, as ignored;
- each item's key is stable -- the same device is the same key on the next
  call, even though Home Assistant gave its flow a new id;
- the report is a full snapshot, sent when it changes and not on every poll;
- a 404 is the feature missing on the server, never the installation gone.

Expected keys and lists are written out by hand, not computed by the code
under test.
"""
import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))

from test_enhanced_permissions import FakeResponse, client_for  # noqa: E402
from test_floorplan import _load, _run  # noqa: E402

api_client = _load("api_client")
const = _load("const")
discovery_mod = _load("discovery")


def _flow(flow_id, handler, source, unique_id=None, placeholders=None, **context):
    ctx = {"source": source}
    if unique_id is not None:
        ctx["unique_id"] = unique_id
    if placeholders is not None:
        ctx["title_placeholders"] = placeholders
    ctx.update(context)
    return {"flow_id": flow_id, "handler": handler, "context": ctx, "step_id": "confirm"}


class _Entry:
    def __init__(self, domain, source, unique_id=None, title=None):
        self.domain = domain
        self.source = source
        self.unique_id = unique_id
        self.title = title


class _FlowManager:
    def __init__(self, flows):
        self.flows = flows

    def async_progress(self):
        return list(self.flows)


class _ConfigEntries:
    def __init__(self, flows=(), entries=()):
        self.flow = _FlowManager(list(flows))
        self.entries = list(entries)

    def async_entries(self):
        return list(self.entries)


class _Hass:
    def __init__(self, flows=(), entries=()):
        self.config_entries = _ConfigEntries(flows, entries)


HUE = _flow(
    "f1", "hue", "zeroconf", unique_id="001788fffe4b1234",
    placeholders={"name": "Hue Bridge 4B1234", "host": "192.168.10.23"},
)
TV_NO_UID = _flow(
    "f2", "webostv", "ssdp", placeholders={"host": "192.168.10.40", "model": "OLED65C3"},
)
USER_FLOW = _flow("f3", "hue", "user")
REAUTH_FLOW = _flow("f4", "sonos", "reauth", unique_id="RINCON_1")
RECONFIGURE_FLOW = _flow("f5", "cast", "reconfigure", unique_id="abc")
IGNORED_SONOS = _Entry("sonos", "ignore", unique_id="RINCON_000E58", title="Kitchen Sonos")
SET_UP_CAST = _Entry("cast", "zeroconf", unique_id="cast-1", title="Living Room TV")


class CollectTest(unittest.TestCase):
    def test_the_report_is_discovered_and_ignored_items_only(self):
        hass = _Hass(
            flows=[HUE, TV_NO_UID, USER_FLOW, REAUTH_FLOW, RECONFIGURE_FLOW],
            entries=[IGNORED_SONOS, SET_UP_CAST],
        )
        items, truncated = discovery_mod.collect_discovered(hass)
        self.assertFalse(truncated)
        self.assertEqual(
            items,
            [
                {"key": "hue:001788fffe4b1234", "domain": "hue", "source": "zeroconf",
                 "name": "Hue Bridge 4B1234", "host": "192.168.10.23", "ignored": False},
                {"key": "sonos:RINCON_000E58", "domain": "sonos", "source": "ignore",
                 "name": "Kitchen Sonos", "host": None, "ignored": True},
                {"key": "webostv:h:80d00f7bac94", "domain": "webostv", "source": "ssdp",
                 "name": "OLED65C3", "host": "192.168.10.40", "ignored": False},
            ],
        )

    def test_a_user_started_flow_is_never_reported(self):
        hass = _Hass(flows=[USER_FLOW, REAUTH_FLOW, RECONFIGURE_FLOW])
        self.assertEqual(discovery_mod.collect_discovered(hass), ([], False))

    def test_an_ignored_entry_is_reported_as_ignored(self):
        items, _ = discovery_mod.collect_discovered(_Hass(entries=[IGNORED_SONOS]))
        self.assertEqual(len(items), 1)
        self.assertIs(items[0]["ignored"], True)
        self.assertEqual(items[0]["source"], "ignore")

    def test_the_key_is_stable_when_home_assistant_rediscovers_the_device(self):
        first = discovery_mod.collect_discovered(_Hass(flows=[HUE, TV_NO_UID]))[0]
        rediscovered = [
            _flow("zz-new-id", "hue", "zeroconf", unique_id="001788fffe4b1234",
                  placeholders={"name": "Hue Bridge 4B1234", "host": "192.168.10.23"}),
            _flow("yy-new-id", "webostv", "ssdp",
                  placeholders={"host": "192.168.10.40", "model": "OLED65C3"}),
        ]
        second = discovery_mod.collect_discovered(_Hass(flows=rediscovered))[0]
        self.assertEqual([i["key"] for i in first], ["hue:001788fffe4b1234", "webostv:h:80d00f7bac94"])
        self.assertEqual([i["key"] for i in second], ["hue:001788fffe4b1234", "webostv:h:80d00f7bac94"])

    def test_without_a_host_the_name_makes_the_key(self):
        flow = _flow("f", "sonos", "zeroconf", placeholders={"name": "Living Room Speaker"})
        items, _ = discovery_mod.collect_discovered(_Hass(flows=[flow]))
        self.assertEqual(items[0]["key"], "sonos:h:7d792aa2cc65")

    def test_the_same_device_found_twice_is_one_item(self):
        ssdp = _flow("f9", "hue", "ssdp", unique_id="001788fffe4b1234")
        items, _ = discovery_mod.collect_discovered(_Hass(flows=[HUE, ssdp]))
        self.assertEqual([i["key"] for i in items], ["hue:001788fffe4b1234"])

    def test_this_integration_and_a_malformed_domain_are_left_out(self):
        flows = [
            _flow("a", "ha_dispatch_client", "zeroconf", unique_id="x"),
            _flow("b", "Bad Domain", "zeroconf", unique_id="y"),
        ]
        self.assertEqual(discovery_mod.collect_discovered(_Hass(flows=flows)), ([], False))

    def test_every_discovery_source_in_the_contract_counts(self):
        sources = ["zeroconf", "ssdp", "dhcp", "homekit", "bluetooth", "usb", "mqtt",
                   "hassio", "integration_discovery", "discovery"]
        flows = [_flow(s, "hue", s, unique_id=s) for s in sources]
        items, _ = discovery_mod.collect_discovered(_Hass(flows=flows))
        self.assertEqual(sorted(i["source"] for i in items), sorted(sources))

    def test_a_long_list_is_cut_at_200_and_says_so(self):
        flows = [_flow(str(i), "hue", "zeroconf", unique_id=f"u{i:04d}") for i in range(205)]
        items, truncated = discovery_mod.collect_discovered(_Hass(flows=flows))
        self.assertTrue(truncated)
        self.assertEqual(len(items), 200)

    def test_a_host_with_no_flow_manager_reports_nothing(self):
        class Bare:
            pass

        self.assertEqual(discovery_mod.collect_discovered(Bare()), ([], False))


class _Api:
    def __init__(self, error=None):
        self.sent = []
        self.error = error

    async def report_discovered(self, installation_id, items, truncated=False):
        if self.error is not None:
            raise self.error
        self.sent.append((installation_id, [i["key"] for i in items], truncated))


class _Coordinator:
    def __init__(self, api):
        self.api_client = api
        self.installation_id = "inst-1"


class CadenceTest(unittest.TestCase):
    def _reporter(self, hass, api):
        self.now = 1000.0
        return discovery_mod.HADispatchDiscovery(
            hass, _Coordinator(api), clock=lambda: self.now
        )

    def test_an_empty_list_is_a_real_report(self):
        api = _Api()
        _run(self._reporter(_Hass(), api).async_tick())
        self.assertEqual(api.sent, [("inst-1", [], False)])

    def test_an_unchanged_list_is_not_sent_on_every_poll(self):
        api = _Api()
        reporter = self._reporter(_Hass(flows=[HUE]), api)
        _run(reporter.async_tick())
        self.now += 60
        _run(reporter.async_tick())
        self.assertEqual(len(api.sent), 1)

    def test_a_change_is_sent_at_once_as_a_full_snapshot(self):
        api = _Api()
        hass = _Hass(flows=[HUE])
        reporter = self._reporter(hass, api)
        _run(reporter.async_tick())
        hass.config_entries = _ConfigEntries(flows=[HUE, TV_NO_UID])
        _run(reporter.async_tick())
        self.assertEqual(api.sent[-1][1], ["hue:001788fffe4b1234", "webostv:h:80d00f7bac94"])

    def test_it_is_sent_again_after_six_hours(self):
        api = _Api()
        reporter = self._reporter(_Hass(flows=[HUE]), api)
        _run(reporter.async_tick())
        self.now += 6 * 60 * 60 + 1
        _run(reporter.async_tick())
        self.assertEqual(len(api.sent), 2)

    def test_a_server_without_the_feature_is_asked_once(self):
        api = _Api(error=api_client.DiscoveryUnavailable("404"))
        reporter = self._reporter(_Hass(flows=[HUE]), api)
        _run(reporter.async_tick())
        self.assertFalse(reporter.available)
        api.error = None
        _run(reporter.async_tick())
        self.assertEqual(api.sent, [])

    def test_a_failed_send_is_tried_again_next_poll(self):
        import aiohttp

        api = _Api(error=aiohttp.ClientError("down"))
        reporter = self._reporter(_Hass(flows=[HUE]), api)
        _run(reporter.async_tick())
        api.error = None
        _run(reporter.async_tick())
        self.assertEqual(len(api.sent), 1)

    def test_nothing_it_raises_reaches_the_poll(self):
        _run(self._reporter(_Hass(flows=[HUE]), _Api(error=RuntimeError("boom"))).async_tick())


class WireTest(unittest.TestCase):
    def test_a_404_is_unavailable_and_never_gone(self):
        client, _ = client_for(FakeResponse(404))
        with self.assertRaises(api_client.DiscoveryUnavailable) as caught:
            asyncio.run(client.report_discovered(7, []))
        self.assertNotIsInstance(caught.exception, api_client.InstallationGoneError)
        self.assertNotIsInstance(caught.exception, api_client.InstallationAuthError)

    def test_the_error_is_not_an_auth_error_by_inheritance_either(self):
        self.assertFalse(
            issubclass(api_client.DiscoveryUnavailable, api_client.InstallationAuthError)
        )

    def test_a_401_is_still_an_auth_error(self):
        client, _ = client_for(FakeResponse(401))
        with self.assertRaises(api_client.InstallationAuthError):
            asyncio.run(client.report_discovered(7, []))

    def test_the_path_and_body_are_the_contract(self):
        client, session = client_for(FakeResponse(204))
        item = {"key": "hue:1", "domain": "hue", "source": "zeroconf",
                "name": None, "host": None, "ignored": False}
        asyncio.run(client.report_discovered(7, [item], truncated=True))
        method, url, body, _ = session.calls[0]
        self.assertEqual(method, "POST")
        self.assertEqual(url, "https://app.hadispatch.app/api/v1/installations/7/discovered")
        self.assertEqual(body, {"items": [item], "truncated": True})


class WiringTest(unittest.TestCase):
    """__init__.py cannot be imported here; read it, and the coordinator."""

    def _source(self, name):
        base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "custom_components", "ha_dispatch_client")
        with open(os.path.join(base, name), encoding="utf-8") as handle:
            return handle.read()

    def test_setup_wires_it_and_the_coordinator_ticks_it(self):
        self.assertIn("coordinator.discovery = HADispatchDiscovery(hass, coordinator)",
                      self._source("__init__.py"))
        self.assertIn("await self.discovery.async_tick()", self._source("coordinator.py"))


if __name__ == "__main__":
    unittest.main()
