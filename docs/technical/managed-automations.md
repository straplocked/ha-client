# Managed Automations

Automations are templates in Dispatch ("Open and close", "Lights at sunset",
"Scene at a time"). Dispatch renders them into Home Assistant automation
config; this client writes them into the house's own `automations.yaml`, so
they appear in Settings -> Automations and can be edited there like any other.

Module: `custom_components/ha_dispatch_client/automations.py`
(`HADispatchAutomations`). Built in 1.14.0; 1.14.1 removes a retired automation's entity-registry row (as HA's editor does), so a removal is never reported as an unavailable automation. Tests: `tests/test_automations.py`.

The client is not a dumb writer. It is the last check between a server and
the homeowner's house, and everything below is enforced here whatever the
server says.

## Desired state

`GET /api/v1/installations/{id}/automations`, every coordinator cycle:

```json
{"version": "3f9a...", "automations": [{"id": "ha_dispatch_12", "alias": "...",
  "description": "Managed by HA Dispatch. ...", "mode": "single",
  "triggers": [...], "conditions": [...], "actions": [...]}]}
```

A disabled template is simply absent, and the client removes what is absent.
A **404** means the server predates the feature: `AutomationsUnavailable`,
asked once per run, and **never** `InstallationGoneError`.

## The local refusal policy (per automation)

An automation is refused -- reported in `rejected` with the reason, not
written, and any earlier copy of it taken out -- when any of these hold. Its
valid siblings are still written.

| Rule | Reason |
|---|---|
| `id` not matching `^ha_dispatch_[0-9]+$` | `invalid_id` |
| A template marker (`{{`, `{%`, `{#` -- the same markers Home Assistant uses) in any string or key, at any depth | `template_not_allowed` |
| A top-level key outside `id, alias, description, mode, triggers, conditions, actions` | `key_not_allowed:<key>` |
| A trigger outside `time, sun, state, homeassistant` | `trigger_not_allowed:<kind>` |
| A condition outside `time, sun, state, and, or, not, trigger` (recursing into `and`/`or`/`not`) | `condition_not_allowed:<kind>` |
| A service outside the domains `light, switch, media_player, scene` | `action_not_allowed:<domain.service>` |
| A step that is not a service call, `choose`, `if`, `delay` or `sequence` (e.g. `event`, `repeat`, `variables`, `wait_template`) | `action_not_allowed:<kind>` |
| A service-call key outside `action, service, target, data, entity_id, metadata, alias, enabled, continue_on_error` (e.g. `response_variable`, `service_template`) | `key_not_allowed:<key>` |
| A second automation with the same id | `duplicate_id` (keyed `index:<n>`) |
| Missing triggers or actions, wrong types, nesting deeper than 12 | `malformed:<where>` |

`choose` options (`conditions` + `sequence`), `default`, `if`/`then`/`else`
and `sequence` are checked recursively with the same rules.

**`trigger` is allowed as a condition although the contract's list omits it.**
The "Open and close" and "Lights at sunset" templates are one automation with
two triggers and a `choose` between them; `condition: trigger, id: open` is
the only way to tell which fired. It compares a trigger id with a literal --
data, not code.

## Writing

In order; the first that fails decides the status.

1. **The grant.** Only when this client's own enhanced-permissions record
   says `granted` -- asked once more before a "no" is believed, the same rule
   as area sync in `floorplan.py`. Not granted: nothing written,
   `refused` / `enhanced_permissions`. A grant revoked later leaves what is
   there; nothing is removed. Once a refusal of a version has been reported
   the extra ask is skipped, so a house without the grant is not asked twice
   a minute.
2. **The include.** `configuration.yaml` must have a top-level
   `automation: !include automations.yaml` (a labelled `automation ui:` and a
   quoted file name count). The file is scanned line by line and never parsed
   or written. Missing: `unsupported` / `no_automations_yaml`, nothing
   written.
3. **The merge**, the way Home Assistant's own editor does it: load the list,
   replace ours in place by id, append new ones in the server's order, remove
   ours that are no longer wanted, dump with Home Assistant's YAML dumper and
   write atomically (temp file, same mode, symlink followed). **Only entries
   whose id starts `ha_dispatch_` are touched**; every other automation keeps
   its content and its order. Written **only when the merged list differs**
   from what is on disk, then `automation.reload`. Never a restart, never
   `configuration.yaml`.
4. A file holding a YAML tag (`!secret`, `!include`, ...) is refused --
   `failed` / `automations_yaml_has_tags` -- rather than re-dumped, which
   would inline a secret into plain text. Other failures:
   `automations_yaml_invalid`, `automations_yaml_not_a_list`,
   `automations_yaml_unreadable`, `write_failed`, `reload_failed` (the reload
   is owed and retried next cycle without another write), `bad_payload`.

A desired `version` equal to the last one applied writes nothing, even if the
homeowner has since edited one of ours in Home Assistant; that edit is
overwritten on the next change of version, as each automation's description
says. The last applied version is persisted (`ha_dispatch_client.automations`
store), so a restart is not a change.

## Status

`POST /api/v1/installations/{id}/automations/status`, answered `204`:

```json
{"version": "3f9a...", "state": "applied", "reason": null,
 "applied": ["ha_dispatch_12"],
 "rejected": {"ha_dispatch_13": "action_not_allowed:shell_command.run"},
 "checked_at": "2026-12-17T03:00:00Z"}
```

`state` is `applied | refused | failed | unsupported`; `applied` is the ids of
ours now in `automations.yaml`. Sent when the version or state changes and at
least every 6 hours; a failed send is retried next cycle.
