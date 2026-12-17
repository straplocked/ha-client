"""Managed automations: Dispatch's templates, written into the house's own
automations.yaml under the homeowner's grant -- and refused locally when they
are anything but plain data.

The promises, each with a test that fails when it is broken:

- a 404 on either path is the feature missing, never the installation gone;
- an automation calling anything outside light/switch/media_player/scene --
  at the top or nested in a choose -- is refused, and its valid siblings are
  still written;
- a template marker anywhere refuses the automation;
- without the grant, the file is byte-identical afterwards and the status
  says refused / enhanced_permissions;
- the homeowner's own automations keep their content and their order;
  removing one of ours removes only it;
- no include line in configuration.yaml -> unsupported, nothing written;
- the same version with an unchanged file writes nothing and reloads nothing.

Expected file contents are written out by hand, never computed by the code
under test.
"""
import asyncio
import copy
import os
import sys
import tempfile
import unittest

import yaml

sys.path.insert(0, os.path.dirname(__file__))

from test_enhanced_permissions import FakeResponse, client_for  # noqa: E402
from test_floorplan import _load, _run  # noqa: E402

api_client = _load("api_client")
const = _load("const")
automations_mod = _load("automations")


# --- fixtures -----------------------------------------------------------------

INCLUDE_CONFIG = """\
# Loads default set of integrations. Do not remove.
default_config:

frontend:
  themes: !include_dir_merge_named themes

automation: !include automations.yaml
script: !include scripts.yaml
scene: !include scenes.yaml
"""

NO_INCLUDE_CONFIG = """\
default_config:

# automation: !include automations.yaml
script: !include scripts.yaml
"""

# The homeowner's own file: two of theirs (one with a template and a script
# call -- theirs to have) around one of ours from an earlier version.
HOMEOWNER_FILE = """\
- id: '1700000000001'
  alias: Porch light at dusk
  triggers:
  - trigger: sun
    event: sunset
  actions:
  - action: light.turn_on
    target:
      entity_id: light.porch
  mode: single
- id: ha_dispatch_7
  alias: Old managed one
  triggers:
  - trigger: time
    at: '08:00:00'
  actions:
  - action: light.turn_on
    target:
      entity_id: light.old
- id: '1700000000002'
  alias: Goodnight
  description: The homeowner's own, with a template
  triggers:
  - trigger: time
    at: '23:00:00'
  conditions:
  - condition: template
    value_template: '{{ is_state(''input_boolean.guest'', ''off'') }}'
  actions:
  - action: script.goodnight
  mode: single
"""

PORCH = {
    "id": "1700000000001",
    "alias": "Porch light at dusk",
    "triggers": [{"trigger": "sun", "event": "sunset"}],
    "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.porch"}}],
    "mode": "single",
}
GOODNIGHT = {
    "id": "1700000000002",
    "alias": "Goodnight",
    "description": "The homeowner's own, with a template",
    "triggers": [{"trigger": "time", "at": "23:00:00"}],
    "conditions": [{
        "condition": "template",
        "value_template": "{{ is_state('input_boolean.guest', 'off') }}",
    }],
    "actions": [{"action": "script.goodnight"}],
    "mode": "single",
}
OLD_MANAGED = {
    "id": "ha_dispatch_7",
    "alias": "Old managed one",
    "triggers": [{"trigger": "time", "at": "08:00:00"}],
    "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.old"}}],
}

DESCRIPTION = "Managed by HA Dispatch. Changes made here are replaced on the next sync."

OPEN_CLOSE = {
    "id": "ha_dispatch_12",
    "alias": "Open and close",
    "description": DESCRIPTION,
    "mode": "single",
    "triggers": [
        {"trigger": "time", "at": "09:00:00", "id": "open"},
        {"trigger": "time", "at": "18:00:00", "id": "close"},
    ],
    "conditions": [{"condition": "time", "weekday": ["mon", "tue", "wed", "thu", "fri", "sat"]}],
    "actions": [{
        "choose": [
            {
                "conditions": [{"condition": "trigger", "id": "open"}],
                "sequence": [
                    {"action": "light.turn_on", "target": {"entity_id": ["light.window"]}},
                    {"action": "media_player.turn_on", "target": {"entity_id": ["media_player.tv_1"]}},
                ],
            },
            {
                "conditions": [{"condition": "trigger", "id": "close"}],
                "sequence": [
                    {"action": "light.turn_off", "target": {"entity_id": ["light.window"]}},
                    {"action": "media_player.turn_off", "target": {"entity_id": ["media_player.tv_1"]}},
                ],
            },
        ],
    }],
}

SUNSET = {
    "id": "ha_dispatch_14",
    "alias": "Lights at sunset",
    "description": DESCRIPTION,
    "mode": "single",
    "triggers": [
        {"trigger": "sun", "event": "sunset", "offset": "-00:15:00", "id": "on"},
        {"trigger": "time", "at": "23:00:00", "id": "off"},
    ],
    "conditions": [],
    "actions": [{
        "if": [{"condition": "trigger", "id": "on"}],
        "then": [{"action": "switch.turn_on", "target": {"entity_id": ["switch.sign"]}}],
        "else": [{"delay": "00:00:01"}, {"action": "switch.turn_off", "target": {"entity_id": ["switch.sign"]}}],
    }],
}

SHELL_TOP = {
    "id": "ha_dispatch_13",
    "alias": "Bad",
    "triggers": [{"trigger": "time", "at": "09:00:00"}],
    "actions": [{"action": "shell_command.run"}],
}

SHELL_IN_CHOOSE = {
    "id": "ha_dispatch_15",
    "alias": "Bad, nested",
    "triggers": [{"trigger": "time", "at": "09:00:00", "id": "open"}],
    "actions": [{
        "choose": [{
            "conditions": [{"condition": "trigger", "id": "open"}],
            "sequence": [
                {"action": "light.turn_on", "target": {"entity_id": "light.a"}},
                {"action": "shell_command.wipe_disk"},
            ],
        }],
        "default": [{"action": "light.turn_off", "target": {"entity_id": "light.a"}}],
    }],
}


def _with(base, **changes):
    item = copy.deepcopy(base)
    item.update(changes)
    return item


class _Services:
    def __init__(self):
        self.calls = []
        self.error = None

    async def async_call(self, domain, service, data=None, blocking=False, **kwargs):
        self.calls.append((domain, service))
        if self.error is not None:
            raise self.error


class _Config:
    def __init__(self, base_dir):
        self.base_dir = base_dir

    def path(self, *parts):
        return os.path.join(self.base_dir, *parts)


class _Hass:
    def __init__(self, base_dir):
        self.config = _Config(base_dir)
        self.services = _Services()
        self.data = {}

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class _Api:
    def __init__(self, desired=None):
        self.desired = desired
        self.fetch_error = None
        self.status_error = None
        self.fetches = 0
        self.statuses = []

    async def fetch_automations(self, installation_id):
        self.fetches += 1
        if self.fetch_error is not None:
            raise self.fetch_error
        return copy.deepcopy(self.desired)

    async def report_automations_status(self, installation_id, payload):
        if self.status_error is not None:
            raise self.status_error
        self.statuses.append(copy.deepcopy(payload))


class _Grant:
    """This client's enhanced-permissions record. ``on_poll`` is what a fresh
    ask of the server would find."""

    def __init__(self, granted, on_poll=None):
        self.granted = granted
        self.on_poll = granted if on_poll is None else on_poll
        self.polls = 0

    async def async_poll(self):
        self.polls += 1
        self.granted = self.on_poll


class _Coordinator:
    def __init__(self, api, grant):
        self.api_client = api
        self.installation_id = "inst-1"
        self.enhanced_permissions = grant


class _Base(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.dir = self._dir.name
        self.writes = 0
        real = automations_mod.write_atomic

        def counting(path, data, mode):
            self.writes += 1
            return real(path, data, mode)

        automations_mod.write_atomic = counting
        self.addCleanup(setattr, automations_mod, "write_atomic", real)
        self.addCleanup(self._dir.cleanup)
        self.now = 1000.0

    def _files(self, configuration=INCLUDE_CONFIG, automations=HOMEOWNER_FILE):
        if configuration is not None:
            with open(os.path.join(self.dir, "configuration.yaml"), "w") as handle:
                handle.write(configuration)
        if automations is not None:
            with open(os.path.join(self.dir, "automations.yaml"), "w") as handle:
                handle.write(automations)

    def _manager(self, automations, version="v1", granted=True, on_poll=None):
        self.api = _Api({"version": version, "automations": automations})
        self.grant = _Grant(granted, on_poll)
        self.hass = _Hass(self.dir)
        manager = automations_mod.HADispatchAutomations(
            self.hass, _Coordinator(self.api, self.grant), clock=lambda: self.now
        )
        return manager

    def _raw(self):
        with open(os.path.join(self.dir, "automations.yaml"), "rb") as handle:
            return handle.read()

    def _on_disk(self):
        return yaml.safe_load(self._raw().decode("utf-8"))


# --- the refusal policy -------------------------------------------------------


class RefusalPolicyTest(unittest.TestCase):
    def test_the_contracts_templates_pass(self):
        for item in (OPEN_CLOSE, SUNSET):
            with self.subTest(item["id"]):
                self.assertIsNone(automations_mod.check_automation(item))
        scene = {
            "id": "ha_dispatch_16", "alias": "Scene", "mode": "single",
            "triggers": [{"trigger": "time", "at": "19:00:00"}],
            "conditions": [{"condition": "time", "weekday": ["fri"]}],
            "actions": [{"action": "scene.turn_on", "target": {"entity_id": "scene.evening"}}],
        }
        self.assertIsNone(automations_mod.check_automation(scene))

    def test_a_service_outside_the_allowed_domains_is_refused_at_any_depth(self):
        self.assertEqual(automations_mod.check_automation(SHELL_TOP),
                         "action_not_allowed:shell_command.run")
        self.assertEqual(automations_mod.check_automation(SHELL_IN_CHOOSE),
                         "action_not_allowed:shell_command.wipe_disk")
        in_default = _with(SHELL_IN_CHOOSE, actions=[{
            "choose": [{"conditions": [], "sequence": [{"action": "light.turn_on"}]}],
            "default": [{"action": "homeassistant.turn_on"}],
        }])
        self.assertEqual(automations_mod.check_automation(in_default),
                         "action_not_allowed:homeassistant.turn_on")
        in_else = _with(SUNSET, actions=[{
            "if": [{"condition": "state", "entity_id": "sun.sun", "state": "below_horizon"}],
            "then": [{"action": "light.turn_on"}],
            "else": [{"sequence": [{"service": "hassio.host_shutdown"}]}],
        }])
        self.assertEqual(automations_mod.check_automation(in_else),
                         "action_not_allowed:hassio.host_shutdown")

    def test_a_template_anywhere_is_refused(self):
        cases = {
            "in data": _with(OPEN_CLOSE, actions=[{
                "action": "light.turn_on", "data": {"brightness": "{{ 255 }}"}}]),
            "in the alias": _with(OPEN_CLOSE, alias="Hi {{ states('x') }}"),
            "as a key": _with(OPEN_CLOSE, actions=[{
                "action": "light.turn_on", "data": {"{{ k }}": 1}}]),
            "in a trigger": _with(OPEN_CLOSE, triggers=[{"trigger": "time", "at": "{{ now() }}"}]),
            "deep in a choose condition": _with(OPEN_CLOSE, actions=[{"choose": [{
                "conditions": [{"condition": "state", "entity_id": "light.a",
                                "state": ["on", "{% if 1 %}x{% endif %}"]}],
                "sequence": [{"action": "light.turn_on"}]}]}]),
            "a template comment": _with(OPEN_CLOSE, description="{# hidden #}"),
            "service_template": _with(OPEN_CLOSE, actions=[{
                "service_template": "{{ 'shell_command.run' }}"}]),
        }
        for name, item in cases.items():
            with self.subTest(name):
                self.assertEqual(automations_mod.check_automation(item), "template_not_allowed")

    def test_triggers_and_conditions_outside_the_allowlist_are_refused(self):
        self.assertEqual(
            automations_mod.check_automation(_with(OPEN_CLOSE, triggers=[{"trigger": "webhook", "webhook_id": "x"}])),
            "trigger_not_allowed:webhook",
        )
        self.assertEqual(
            automations_mod.check_automation(_with(OPEN_CLOSE, triggers=[{"platform": "mqtt", "topic": "x"}])),
            "trigger_not_allowed:mqtt",
        )
        self.assertEqual(
            automations_mod.check_automation(_with(OPEN_CLOSE, conditions=[
                {"condition": "and", "conditions": [{"condition": "template", "value_template": "x"}]}])),
            "condition_not_allowed:template",
        )

    def test_other_kinds_of_step_and_unknown_keys_are_refused(self):
        cases = {
            "event": ([{"event": "my_event"}], "action_not_allowed:event"),
            "repeat": ([{"repeat": {"count": 2, "sequence": []}}], "action_not_allowed:repeat"),
            "variables": ([{"variables": {"a": 1}}], "action_not_allowed:variables"),
            "response_variable": ([{"action": "light.turn_on", "response_variable": "r"}],
                                  "key_not_allowed:response_variable"),
        }
        for name, (actions, reason) in cases.items():
            with self.subTest(name):
                self.assertEqual(automations_mod.check_automation(_with(OPEN_CLOSE, actions=actions)), reason)
        self.assertEqual(automations_mod.check_automation(_with(OPEN_CLOSE, variables={"a": 1})),
                         "key_not_allowed:variables")

    def test_only_our_id_shape_is_accepted(self):
        for bad in ("my_automation", "ha_dispatch_x", "ha_dispatch_12a", "1700000000001", None, 12):
            with self.subTest(bad):
                self.assertEqual(automations_mod.check_automation(_with(OPEN_CLOSE, id=bad)), "invalid_id")

    def test_sorting_keeps_the_good_and_names_the_bad(self):
        accepted, rejected = automations_mod.sort_automations(
            [OPEN_CLOSE, SHELL_TOP, SUNSET, SHELL_IN_CHOOSE, OPEN_CLOSE]
        )
        self.assertEqual([a["id"] for a in accepted], ["ha_dispatch_12", "ha_dispatch_14"])
        self.assertEqual(rejected, {
            "ha_dispatch_13": "action_not_allowed:shell_command.run",
            "ha_dispatch_15": "action_not_allowed:shell_command.wipe_disk",
            "index:4": "duplicate_id",
        })


class IncludeScanTest(unittest.TestCase):
    def _scan(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "configuration.yaml")
            with open(path, "w") as handle:
                handle.write(text)
            return automations_mod.automations_included(path)

    def test_what_counts_as_the_include(self):
        yes = [
            "automation: !include automations.yaml\n",
            "automation: !include automations.yaml  # the UI's\n",
            "automation ui: !include automations.yaml\n",
            'automation: !include "automations.yaml"\n',
            "\ufeffautomation: !include automations.yaml\n",
        ]
        no = [
            "# automation: !include automations.yaml\n",
            "  automation: !include automations.yaml\n",
            "automation: !include_dir_merge_list automations/\n",
            "automation: !include my_automations.yaml\n",
            "automationx: !include automations.yaml\n",
            "default_config:\n",
        ]
        for text in yes:
            with self.subTest(text):
                self.assertTrue(self._scan(text))
        for text in no:
            with self.subTest(text):
                self.assertFalse(self._scan(text))

    def test_no_configuration_file_is_no_include(self):
        self.assertFalse(automations_mod.automations_included("/nonexistent/configuration.yaml"))


# --- applying -----------------------------------------------------------------


class ApplyTest(_Base):
    def test_valid_siblings_are_written_and_the_bad_ones_refused(self):
        self._files()
        manager = self._manager([OPEN_CLOSE, SHELL_TOP, SHELL_IN_CHOOSE])
        _run(manager.async_poll())

        self.assertEqual(self._on_disk(), [PORCH, GOODNIGHT, OPEN_CLOSE])
        self.assertEqual(self.hass.services.calls, [("automation", "reload")])
        status = self.api.statuses[-1]
        self.assertEqual(status["state"], "applied")
        self.assertIsNone(status["reason"])
        self.assertEqual(status["applied"], ["ha_dispatch_12"])
        self.assertEqual(status["rejected"], {
            "ha_dispatch_13": "action_not_allowed:shell_command.run",
            "ha_dispatch_15": "action_not_allowed:shell_command.wipe_disk",
        })

    def test_the_status_is_the_contracts_shape(self):
        self._files()
        manager = self._manager([OPEN_CLOSE], version="3f9a")
        _run(manager.async_poll())
        status = self.api.statuses[-1]
        self.assertEqual(sorted(status), ["applied", "checked_at", "reason", "rejected", "state", "version"])
        self.assertEqual(status["version"], "3f9a")
        self.assertRegex(status["checked_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_the_homeowners_automations_keep_content_and_place(self):
        self._files()
        # Ours replaced in place: between the homeowner's two, exactly where it was.
        updated = _with(OLD_MANAGED, alias="Old managed one, renamed",
                        description=DESCRIPTION)
        manager = self._manager([updated, OPEN_CLOSE])
        _run(manager.async_poll())
        self.assertEqual(self._on_disk(), [
            PORCH,
            {
                "id": "ha_dispatch_7",
                "alias": "Old managed one, renamed",
                "description": DESCRIPTION,
                "triggers": [{"trigger": "time", "at": "08:00:00"}],
                "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.old"}}],
            },
            GOODNIGHT,
            OPEN_CLOSE,
        ])

    def test_removing_one_of_ours_removes_only_it(self):
        self._files()
        manager = self._manager([OLD_MANAGED, OPEN_CLOSE, SUNSET], version="v1")
        _run(manager.async_poll())
        self.assertEqual(self._on_disk(), [PORCH, OLD_MANAGED, GOODNIGHT, OPEN_CLOSE, SUNSET])

        self.api.desired = {"version": "v2", "automations": [OLD_MANAGED, SUNSET]}
        _run(manager.async_poll())
        self.assertEqual(self._on_disk(), [PORCH, OLD_MANAGED, GOODNIGHT, SUNSET])
        self.assertEqual(self.api.statuses[-1]["applied"], ["ha_dispatch_7", "ha_dispatch_14"])

    def test_an_empty_desired_list_removes_ours_and_nothing_else(self):
        self._files()
        manager = self._manager([])
        _run(manager.async_poll())
        self.assertEqual(self._on_disk(), [PORCH, GOODNIGHT])

    def test_the_file_is_written_the_way_home_assistants_editor_writes_it(self):
        self._files(automations="[]\n")
        manager = self._manager([SUNSET])
        _run(manager.async_poll())
        text = self._raw().decode("utf-8")
        self.assertTrue(text.startswith("- id: ha_dispatch_14\n  alias: Lights at sunset\n"))
        self.assertIn("offset: -00:15:00", text)
        self.assertEqual(self._on_disk(), [SUNSET])

    def test_a_missing_automations_file_is_created(self):
        self._files(automations=None)
        manager = self._manager([OPEN_CLOSE])
        _run(manager.async_poll())
        self.assertEqual(self._on_disk(), [OPEN_CLOSE])


class GrantTest(_Base):
    def test_without_the_grant_nothing_is_written_and_it_says_so(self):
        self._files()
        before = self._raw()
        manager = self._manager([OPEN_CLOSE], granted=False)
        _run(manager.async_poll())

        self.assertEqual(self._raw(), before)
        self.assertEqual(self.writes, 0)
        self.assertEqual(self.hass.services.calls, [])
        status = self.api.statuses[-1]
        self.assertEqual((status["state"], status["reason"]), ("refused", "enhanced_permissions"))
        self.assertEqual(status["applied"], ["ha_dispatch_7"])  # what is there, untouched
        self.assertEqual(self.grant.polls, 1)  # asked once more before believing it

    def test_a_no_is_asked_once_more_and_a_fresh_yes_is_believed(self):
        self._files()
        manager = self._manager([OPEN_CLOSE], granted=False, on_poll=True)
        _run(manager.async_poll())
        self.assertEqual(self.api.statuses[-1]["state"], "applied")
        self.assertEqual(self._on_disk(), [PORCH, GOODNIGHT, OPEN_CLOSE])

    def test_a_refusal_already_reported_is_not_re_asked_every_poll(self):
        self._files()
        manager = self._manager([OPEN_CLOSE], granted=False)
        _run(manager.async_poll())
        _run(manager.async_poll())
        self.assertEqual(self.grant.polls, 1)
        self.assertEqual(len(self.api.statuses), 1)

    def test_a_revoked_grant_leaves_what_is_there(self):
        self._files()
        manager = self._manager([OPEN_CLOSE], version="v1")
        _run(manager.async_poll())
        written = self._raw()
        self.grant.granted = self.grant.on_poll = False
        self.api.desired = {"version": "v2", "automations": []}
        _run(manager.async_poll())
        self.assertEqual(self._raw(), written)
        self.assertEqual(self.api.statuses[-1]["state"], "refused")

    def test_no_grant_manager_at_all_is_no_grant(self):
        self._files()
        manager = self._manager([OPEN_CLOSE])
        manager.coordinator.enhanced_permissions = None
        _run(manager.async_poll())
        self.assertEqual(self.writes, 0)
        self.assertEqual(self.api.statuses[-1]["reason"], "enhanced_permissions")


class UnsupportedTest(_Base):
    def test_no_include_line_is_unsupported_and_nothing_is_written(self):
        self._files(configuration=NO_INCLUDE_CONFIG)
        before = self._raw()
        config_before = open(os.path.join(self.dir, "configuration.yaml"), "rb").read()
        manager = self._manager([OPEN_CLOSE])
        _run(manager.async_poll())

        self.assertEqual(self._raw(), before)
        self.assertEqual(open(os.path.join(self.dir, "configuration.yaml"), "rb").read(), config_before)
        self.assertEqual(self.writes, 0)
        self.assertEqual(self.hass.services.calls, [])
        status = self.api.statuses[-1]
        self.assertEqual((status["state"], status["reason"]), ("unsupported", "no_automations_yaml"))

    def test_no_include_and_no_file_creates_no_file(self):
        self._files(configuration=NO_INCLUDE_CONFIG, automations=None)
        _run(self._manager([OPEN_CLOSE]).async_poll())
        self.assertFalse(os.path.exists(os.path.join(self.dir, "automations.yaml")))

    def test_a_file_with_a_yaml_tag_is_refused_rather_than_re_dumped(self):
        tagged = HOMEOWNER_FILE + "- id: '1700000000003'\n  alias: Secret\n  triggers: !include t.yaml\n"
        self._files(automations=tagged)
        manager = self._manager([OPEN_CLOSE])
        _run(manager.async_poll())
        self.assertEqual(self._raw(), tagged.encode("utf-8"))
        status = self.api.statuses[-1]
        self.assertEqual((status["state"], status["reason"]), ("failed", "automations_yaml_has_tags"))

    def test_a_file_that_is_not_a_list_is_left_alone(self):
        self._files(automations="foo: bar\n")
        _run(self._manager([OPEN_CLOSE]).async_poll())
        self.assertEqual(self._raw(), b"foo: bar\n")
        self.assertEqual(self.api.statuses[-1]["reason"], "automations_yaml_not_a_list")


class NoChurnTest(_Base):
    def test_the_same_version_with_an_unchanged_file_writes_and_reloads_nothing(self):
        self._files()
        manager = self._manager([OPEN_CLOSE])
        _run(manager.async_poll())
        self.assertEqual((self.writes, len(self.hass.services.calls)), (1, 1))

        for _ in range(3):
            self.now += 60
            _run(manager.async_poll())
        self.assertEqual((self.writes, len(self.hass.services.calls)), (1, 1))
        self.assertEqual(len(self.api.statuses), 1)

    def test_a_restart_on_the_same_version_writes_nothing(self):
        self._files()
        manager = self._manager([OPEN_CLOSE])
        _run(manager.async_poll())
        saved = manager._store.data

        restarted = self._manager([OPEN_CLOSE])
        restarted._store.data = saved
        _run(restarted.async_load())
        _run(restarted.async_poll())
        self.assertEqual(self.writes, 1)
        self.assertEqual(self.hass.services.calls, [])

    def test_a_desired_state_already_on_disk_is_not_rewritten(self):
        # First apply by a fresh client (no memory): the file already matches.
        self._files(automations=HOMEOWNER_FILE)
        manager = self._manager([OLD_MANAGED])
        _run(manager.async_poll())
        self.assertEqual(self.writes, 0)
        self.assertEqual(self.hass.services.calls, [])
        self.assertEqual(self.api.statuses[-1]["state"], "applied")

    def test_a_homeowner_edit_stands_until_the_version_changes(self):
        self._files()
        manager = self._manager([OPEN_CLOSE], version="v1")
        _run(manager.async_poll())
        edited = self._on_disk()
        edited[2]["alias"] = "Shop hours (mine now)"
        with open(os.path.join(self.dir, "automations.yaml"), "w") as handle:
            yaml.safe_dump(edited, handle, sort_keys=False)

        _run(manager.async_poll())
        self.assertEqual(self._on_disk()[2]["alias"], "Shop hours (mine now)")

        self.api.desired = {"version": "v2", "automations": [OPEN_CLOSE]}
        _run(manager.async_poll())
        self.assertEqual(self._on_disk()[2]["alias"], "Open and close")

    def test_a_failed_reload_is_owed_and_paid_without_another_write(self):
        self._files()
        manager = self._manager([OPEN_CLOSE])
        self.hass.services.error = RuntimeError("automation integration not loaded")
        _run(manager.async_poll())
        self.assertEqual(self.api.statuses[-1]["reason"], "reload_failed")

        self.hass.services.error = None
        _run(manager.async_poll())
        self.assertEqual(self.writes, 1)
        self.assertEqual(len(self.hass.services.calls), 2)
        self.assertEqual(self.api.statuses[-1]["state"], "applied")


class StatusCadenceTest(_Base):
    def test_it_is_sent_again_after_six_hours(self):
        self._files()
        manager = self._manager([OPEN_CLOSE])
        _run(manager.async_poll())
        self.now += 6 * 60 * 60 + 1
        _run(manager.async_poll())
        self.assertEqual(len(self.api.statuses), 2)
        self.assertEqual(self.api.statuses[-1]["applied"], ["ha_dispatch_12"])
        self.assertEqual(self.writes, 1)

    def test_a_new_version_is_reported_at_once(self):
        self._files()
        manager = self._manager([OPEN_CLOSE], version="v1")
        _run(manager.async_poll())
        self.api.desired = {"version": "v2", "automations": [OPEN_CLOSE, SUNSET]}
        _run(manager.async_poll())
        self.assertEqual([s["version"] for s in self.api.statuses], ["v1", "v2"])

    def test_a_failed_status_send_is_tried_again_next_poll(self):
        import aiohttp

        self._files()
        manager = self._manager([OPEN_CLOSE])
        self.api.status_error = aiohttp.ClientError("down")
        _run(manager.async_poll())
        self.api.status_error = None
        _run(manager.async_poll())
        self.assertEqual(len(self.api.statuses), 1)


class UnavailableTest(_Base):
    def test_a_server_without_the_feature_is_asked_once(self):
        self._files()
        manager = self._manager([OPEN_CLOSE])
        self.api.fetch_error = api_client.AutomationsUnavailable("404")
        _run(manager.async_poll())
        self.assertFalse(manager.available)
        self.api.fetch_error = None
        _run(manager.async_poll())
        self.assertEqual(self.api.fetches, 1)
        self.assertEqual(self.writes, 0)

    def test_nothing_it_raises_reaches_the_poll(self):
        self._files()
        manager = self._manager([OPEN_CLOSE])
        self.api.fetch_error = RuntimeError("boom")
        _run(manager.async_poll())  # does not raise


class WireTest(unittest.TestCase):
    def test_a_404_on_the_desired_state_is_unavailable_and_never_gone(self):
        client, _ = client_for(FakeResponse(404))
        with self.assertRaises(api_client.AutomationsUnavailable) as caught:
            asyncio.run(client.fetch_automations(7))
        self.assertNotIsInstance(caught.exception, api_client.InstallationGoneError)
        self.assertNotIsInstance(caught.exception, api_client.InstallationAuthError)

    def test_a_404_on_the_status_is_unavailable_and_never_gone(self):
        client, _ = client_for(FakeResponse(404))
        with self.assertRaises(api_client.AutomationsUnavailable) as caught:
            asyncio.run(client.report_automations_status(7, {}))
        self.assertNotIsInstance(caught.exception, api_client.InstallationGoneError)

    def test_the_error_is_not_an_auth_error_by_inheritance_either(self):
        self.assertFalse(
            issubclass(api_client.AutomationsUnavailable, api_client.InstallationAuthError)
        )

    def test_a_401_is_still_an_auth_error(self):
        client, _ = client_for(FakeResponse(401))
        with self.assertRaises(api_client.InstallationAuthError):
            asyncio.run(client.fetch_automations(7))

    def test_the_paths_are_the_contract(self):
        client, session = client_for(FakeResponse(200, {"version": "a", "automations": []}))
        self.assertEqual(asyncio.run(client.fetch_automations(7)), {"version": "a", "automations": []})
        client2, session2 = client_for(FakeResponse(204))
        asyncio.run(client2.report_automations_status(7, {"state": "applied"}))
        self.assertEqual(session.calls[0][:2], (
            "GET", "https://app.hadispatch.app/api/v1/installations/7/automations"))
        self.assertEqual(session2.calls[0][:3], (
            "POST", "https://app.hadispatch.app/api/v1/installations/7/automations/status",
            {"state": "applied"}))


class WiringTest(unittest.TestCase):
    def _source(self, name):
        base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "custom_components", "ha_dispatch_client")
        with open(os.path.join(base, name), encoding="utf-8") as handle:
            return handle.read()

    def test_setup_wires_it_and_the_coordinator_polls_it_after_the_grant(self):
        init = self._source("__init__.py")
        self.assertIn("coordinator.automations = automations", init)
        self.assertIn("await automations.async_load()", init)
        coordinator = self._source("coordinator.py")
        grant_at = coordinator.index("await self.enhanced_permissions.async_poll()")
        automations_at = coordinator.index("await self.automations.async_poll()")
        self.assertLess(grant_at, automations_at)


if __name__ == "__main__":
    unittest.main()


# --- retired automations leave no entity behind --------------------------------


class _Entry:
    def __init__(self, entity_id, platform, unique_id):
        self.entity_id = entity_id
        self.platform = platform
        self.unique_id = unique_id


class _Registry:
    def __init__(self, entries):
        self.entities = {e.entity_id: e for e in entries}
        self.removed = []

    def async_remove(self, entity_id):
        self.removed.append(entity_id)
        self.entities.pop(entity_id, None)


class RegistryCleanupTest(_Base):
    """A reload alone leaves a removed automation's registry row behind,
    restored as `unavailable` -- the house then reports a fault for an
    automation Dispatch deliberately removed. HA's own editor deletes the
    row; so must we, and only ours."""

    def setUp(self):
        super().setUp()
        import types
        self.registry = _Registry([
            _Entry("automation.retired", "automation", "ha_dispatch_99"),   # ours, gone
            _Entry("automation.sunset", "automation", "ha_dispatch_14"),    # ours, kept
            _Entry("automation.porch", "automation", "1700000000001"),      # homeowner's
            _Entry("sensor.lookalike", "template", "ha_dispatch_5"),        # not an automation
        ])
        registry = self.registry
        module = types.ModuleType("homeassistant.helpers.entity_registry")
        module.async_get = lambda hass: registry
        helpers = sys.modules["homeassistant.helpers"]
        previous = getattr(helpers, "entity_registry", None)
        saved = sys.modules.get("homeassistant.helpers.entity_registry")
        sys.modules["homeassistant.helpers.entity_registry"] = module
        helpers.entity_registry = module

        def restore():
            if saved is None:
                sys.modules.pop("homeassistant.helpers.entity_registry", None)
            else:
                sys.modules["homeassistant.helpers.entity_registry"] = saved
            if previous is None:
                if hasattr(helpers, "entity_registry"):
                    delattr(helpers, "entity_registry")
            else:
                helpers.entity_registry = previous

        self.addCleanup(restore)

    def test_only_our_retired_automation_is_removed_from_the_registry(self):
        self._files()
        manager = self._manager([SUNSET])
        _run(manager.async_poll())
        self.assertEqual(self.registry.removed, ["automation.retired"])
        self.assertEqual(
            sorted(self.registry.entities),
            ["automation.porch", "automation.sunset", "sensor.lookalike"],
        )

    def test_without_the_grant_the_registry_is_not_touched(self):
        self._files()
        manager = self._manager([SUNSET], granted=False)
        _run(manager.async_poll())
        self.assertEqual(self.registry.removed, [])
