# Updating the Client

How to update the HA Dispatch client integration, and what happens when you do.

> **Availability.** Self-update is built into version 1.5.0 and later, but it
> stays switched off until your HA Dispatch server is set up to serve signed
> releases. Until then the update entity shows "up to date" and you should keep
> using [deploy.sh](deployment.md). Nothing here breaks in the meantime — the
> client simply never sees an update on offer.

---

## The three ways to update

| Route | Best for | Needs |
|-------|----------|-------|
| **Settings → Updates** in Home Assistant | One instance, when you want to watch it happen | Server offering a release |
| **HA Dispatch dashboard** | A fleet, or scheduled overnight updates | Server-side rollout support |
| **[deploy.sh](deployment.md)** over SSH | First install, recovery, air-gapped boxes | Shell access |

---

## Updating from Home Assistant

When the server offers a newer client, an update appears at
**Settings → Updates**, exactly like a Home Assistant core or add-on update.

1. Open **Settings → Updates**
2. Find **HA Dispatch Client**
3. Review the release notes
4. Click **Install**

Home Assistant restarts automatically once the new version is in place. The
restart is required — Python code that is already loaded cannot be swapped out
in a running process.

You can also trigger this from an automation with the
`ha_dispatch_client.install_update` service. See the
[Services Guide](services-guide.md#7-install-client-update).

---

## Updating from the dashboard

From the HA Dispatch dashboard you can:

- See which installations are running which client version
- Push a specific version to one installation or a group
- Turn on **auto-update** per installation
- Set an **update window** so unattended updates only run overnight
- Pin an installation to a version and hold it there

Auto-update is **off by default** on every installation, and turning it on is a
per-installation decision. Installing code unattended is not something to
inherit by accident.

---

## What actually happens during an update

1. The client downloads the release archive from GitHub
2. It checks the archive against a **signature built into the client itself**
3. It inspects the archive contents before extracting anything
4. It copies the current version aside as a backup
5. It moves the new version into place
6. Home Assistant restarts
7. On startup the client confirms the new version is running and tells the server

Steps 2 and 3 happen while your working copy is still untouched. An archive that
fails either check is discarded and nothing on disk changes.

### Why the signature matters

Installing an update means running new code on your Home Assistant machine. The
client only accepts releases signed with a key that is built into the client
itself — the HA Dispatch server never holds that key.

This means that even if your Dispatch server were completely compromised, an
attacker still could not use it to run their own code on your Home Assistant
instances. They could decline to offer updates, or offer an older genuine
release, but not a forged one.

---

## If an update goes wrong

**Be aware:** there is no automatic rollback. If a release fails to load, the
integration's own code does not run either — which means it cannot repair
itself. This is a deliberate limitation, not an oversight, and it is worth
knowing before you enable auto-update.

What protects you instead:

- Every check that can be made is made *before* your working copy is replaced
- The previous version is kept as a backup
- Staged rollouts mean a bad release reaches a few instances, not all of them
- The server notices when an instance goes quiet after starting an update

### Recovering by hand

The previous version is kept at:

```
<config>/.ha_dispatch_client/backups/<version>/
```

To restore it over SSH:

```bash
ssh user@homeassistant.local
```

```bash
rm -rf /config/custom_components/ha_dispatch_client && cp -r /config/.ha_dispatch_client/backups/1.4.0 /config/custom_components/ha_dispatch_client
```

Then restart Home Assistant. Replace `1.4.0` with whichever version is in the
backups directory, and adjust `/config` if your configuration lives elsewhere.

The two most recent backups are kept; older ones are pruned automatically.

---

## Checking what version you have

**In Home Assistant:** Settings → Devices & Services → HA Dispatch Client, or
look at the `update.ha_dispatch_client_update` entity.

**Over SSH:**

```bash
ssh user@homeassistant.local 'cat /config/custom_components/ha_dispatch_client/manifest.json'
```

**In the logs**, after any update attempt:

```bash
ssh user@homeassistant.local 'ha core logs | grep ha_dispatch_client'
```

---

## Troubleshooting

**"No release signing keys are pinned in this build"**
The client was built without a signing key, so it cannot verify any update. This
is the shipped default. Updates must be installed with
[deploy.sh](deployment.md) until your build pins a key.

**"Signature verification FAILED"**
The archive is not signed by a key this client trusts. Nothing was installed.
Do not work around this — it means either the release was built with the wrong
key, or the archive is not the one that was signed.

**"Refusing a release URL on untrusted host"**
The server offered a download from somewhere other than GitHub. Nothing was
installed.

**The update installed but the version did not change**
The swap succeeded but Home Assistant loaded the old code, usually because the
restart did not happen. Restart Home Assistant. Home Assistant also caches
`manifest.json` aggressively — see the caching notes in
[Deployment](deployment.md).

**Home Assistant did not come back after an update**
See [Recovering by hand](#recovering-by-hand) above.

---

## Release notes

### 1.14.1 — Removed automations leave nothing behind

When your installer removes an automation they set up, it now disappears
from Home Assistant completely. Before, it stayed listed as "unavailable".

### 1.14.0 — Automations from your installer, and devices waiting to be set up

**For homeowners.** With hands-off configuration on, your installer can set
up simple automations for you -- open and close at set times, lights at
sunset, a scene at a time of day. They appear in Settings -> Automations with
"Managed by HA Dispatch" in the description; you can edit them there, and a
change from your installer later replaces your edit. Your own automations are
never touched. Without hands-off configuration nothing is written.

**For installers.** The house now tells Dispatch what Home Assistant found on
the network but nobody has set up (a Hue bridge, a TV), including anything
ignored. Setting those up still happens on site. Automations you create in
Dispatch are written into the house once it runs 1.14.0; the house reports
each one as applied, refused (with why), or not supported.

### 1.13.0 — TVs, Hue lights, and any device in any room

**For homeowners.** The room panels on your Home 3D dashboard now control a
TV properly: power, volume, mute, play/pause and switching inputs. Lights you
can dim get a brightness slider; colour bulbs such as Philips Hue also get
warm-to-cool and a row of colours. Scenes get a one-tap Activate button.

**For installers.** The room editor now lists every device the house can
control, not only the ones on the estimate, so you can drag a TV, a Hue lamp
or a Hue scene into a room. Redeploy to send it to the house.

### 1.12.0 — Rooms and Home Assistant areas

**For homeowners.** When your installer updates your Home 3D dashboard, they
can also put your devices into the matching rooms in Home Assistant (Settings >
Areas), so the rooms work in Home Assistant itself and with voice assistants.
This only happens when you have given hands-off permission, and the
notification you get for the dashboard update says how many devices were
filed and which rooms were added. By default, devices you already filed in
a room are left where you put them.

**For installers.** The room editor suggests a room for a device from the
Home Assistant area it is in, and offers the house's area names when you name
a drawn room. Deploy can now also file devices into areas: either only the
ones with no area, or every device into its room's area.

### 1.11.1 — Home Assistant OS updates finish

**For homeowners.** When you approve a Home Assistant OS update, your Home
Assistant now restarts the whole system to finish it, then reports the update
as done. Expect it to be unreachable for a few minutes while it does.

**For installers.** OS update runs no longer fail right after they install.
The run shows "Rebooting" while the host restarts and is confirmed when it
comes back. A host is rebooted at most once per run; one that comes back on
the old version is reported as failed. An OS already staged and waiting for a
reboot is rebooted into if it is the version the run asked for.

### 1.11.0 — Pushed updates install, newer versions reported, plan corrections from Dispatch

**For homeowners.** Nothing to do. Your installer's corrections to where a
device sits on your Home 3D plan can now come from their own screen, and they
appear the next time your plan is sent to your home.

**For installers.** A client release pushed to a house from HA Dispatch now
installs even when that house has automatic updates off, within its update
window and with every signature check unchanged. The component inventory now
carries the latest Core, OS, Supervisor, add-on and community-store version
Home Assistant knows of, so Dispatch can show what is behind and what is up to
date.
Device corrections made on Dispatch ride the next floor plan deploy; a
correction made at the tablet is kept unless Dispatch corrected the same
device, and then Dispatch's wins.

### 1.10.0 — Pair with a code, and ready for the Marketplace

**For homeowners.** Setting up the integration now asks only for the pairing
code your installer made for you; there is no server address to type. A
request for hands-off configuration or for reaching your home from your phone
now says it stays on until you turn it off, and answering it in Home Assistant
has the same effect as answering it on the web page. When your installer turns
hands-off configuration on for you, Home Assistant tells you who, when, and
how to turn it off.

**For installers.** The integration is prepared for the Home Assistant
Marketplace catalog (its own icon, runtime translations, a stated Home
Assistant minimum of 2025.1). On Home Assistant 2026.11 the client now finds
the Marketplace, so a self-update still corrects the version it has on record
and the component inventory still reports what it installed. The signed
self-update is unchanged.

### 1.9.1 — Updates download again

**For installers and technicians.** GitHub changed how it answers a release
download: the redirect now carries a header longer than the HTTP client in
Home Assistant will read, so every self-update since then failed in the
`download` phase with "Got more than 8190 bytes when reading". HA Dispatch
was fixed first and now hands the house the address the redirect lands on,
which is how 1.9.0 reached the fleet. This release also raises the house's
own header limits for that one request, so the next change on GitHub's side
cannot strand a house that is already running it. Nothing changes for the
homeowner, and the archive is still checked against the key built into the
client before anything is written.

### 1.9.0 — Your home, reachable from anywhere

**Your home, reachable from anywhere. Nothing to install.** Open the Home
Assistant app you already use, enter the address your home was given, and
sign in the way you always do. Your login stays yours: your Home Assistant
password and two-factor, applied in your home. We route it. We never see it.
Off in one tap, from the same page you said yes on.

When remote access is switched on, your home tells you. A notification
appears in your own Home Assistant — **Remote access to your home is on** —
with the address to enter in the app, who turned it on (your installer under
the permission you gave them, or your own tap), and a **Turn it off any time**
link. It updates if the address ever changes and disappears when remote
access is turned off.

**For installers and technicians.** The house needs nothing but this update.
Once it is running 1.9.0, offering remote access from HA Dispatch is enough:
the house fetches its certificate and relay token from Dispatch, dials the
relay, and reports its status. No files are placed, no terminal is opened,
and no `http:` block or `trusted_proxies` entry is needed in DNS-only mode
(the status report says `http_block: not_needed`). A house that was set up by
hand before this release keeps working exactly as it is, and is never told
anything it did not ask to be told.

---

## Related Guides

- [Deployment](deployment.md) — deploy.sh, versioning, caching caveats
- [Services Guide](services-guide.md) — the `install_update` service
- [Troubleshooting](troubleshooting.md) — general issues
- [Self-Update design](../technical/self-update.md) — how it works internally
