# Discovery Report

What Home Assistant found on the network but nobody set up, reported to
Dispatch so a technician can see it before visiting. **Report only**: the
client never starts, continues or aborts a config flow. Pairing -- pressing a
Hue bridge's button, accepting a TV's prompt -- happens on site, in the
house's own Home Assistant (Settings -> Devices & services).

Module: `custom_components/ha_dispatch_client/discovery.py`
(`HADispatchDiscovery`). Built in 1.14.0. Tests: `tests/test_discovery.py`.

## What is reported

| Source | Included | `ignored` |
|---|---|---|
| Config flows in progress (`hass.config_entries.flow.async_progress()`) whose `context.source` is one of `zeroconf`, `ssdp`, `dhcp`, `homekit`, `bluetooth`, `usb`, `mqtt`, `hassio`, `integration_discovery`, `discovery` | yes | `false` |
| Config entries with `source == "ignore"` (someone pressed Ignore) | yes | `true` |
| Flows started by a person (`user`, `reauth`, `reconfigure`, `import`, ...) | **never** | -- |
| This integration's own flows, or a handler that is not a valid domain | never | -- |

Per item: `key`, `domain` (the flow's handler), `source`, `name` (from the
flow's `title_placeholders`: `name`, else `model`, else `host`; the entry's
title for an ignored one), `host` (`title_placeholders.host` or
`context.host`; null for an ignored entry), `ignored`.

## The key is stable

The server keys on `key`, so it must survive a restart and a rediscovery
(which gives the flow a new `flow_id`):

- `<domain>:<unique_id>` when the flow has set a unique id;
- `<domain>:h:<sha1(host or name)[:12]>` when it has not;
- `<domain>:u:<sha1(unique_id)[:12]>` when `<domain>:<unique_id>` would be
  longer than 191 characters (the server's column). Not in the contract; it
  only applies to a key the server would otherwise refuse.

Never the flow id. The same device found twice (zeroconf and SSDP) is one
item; if it is also ignored, the ignored item wins.

## Wire

`POST /api/v1/installations/{id}/discovered` -- body
`{"items": [...], "truncated": false}`, answered `204`. A full snapshot every
time, never a delta: the server replaces what it had, and an empty `items` is
a real report (nothing is waiting). Cut at 200 items, sorted by key, with
`truncated: true`.

## Cadence

Checked on the coordinator cycle (in memory, cheap); sent when the digest of
the list changes and at least every 6 hours. A failed send is retried on the
next cycle.

A **404** means the server predates the feature: `DiscoveryUnavailable`,
asked once per run, and **never** `InstallationGoneError` (the re-enrolment
handler would re-register a healthy installation every minute).
