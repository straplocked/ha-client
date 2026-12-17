# Changelog

All notable changes to HA Dispatch Client will be documented in this file.

## [1.14.1] - 2026-12-17

### Fixed
- Removing a managed automation now also removes its entity-registry row, as
  Home Assistant's own editor does. A reload alone left it restored as an
  `unavailable` automation, which the health report then raised as a fault
  for an automation Dispatch had removed on purpose. Each apply also sweeps
  rows left by 1.14.0. Only `automation` rows with a `ha_dispatch_<n>` unique
  id are touched.

## [1.14.0] - 2026-12-16

### Added -- automations from Dispatch, and what is waiting on the network
- Managed automations: Dispatch's automation templates are written into the
  house's own `automations.yaml`, so they show up in Settings -> Automations
  and can be edited there (`GET .../automations`, `POST
  .../automations/status`). Only with hands-off configuration (enhanced
  permissions) on, only where `configuration.yaml` includes
  `automations.yaml`, and only entries whose id starts `ha_dispatch_` --
  every other automation keeps its content and its place. Each automation
  passes a local allowlist first (time/sun/state/homeassistant triggers;
  light, switch, media player and scene actions; no templates anywhere); one
  that fails is refused and reported while the rest are written. The file is
  written only when something changed, then automations are reloaded; Home
  Assistant is never restarted.
- Discovered devices: what Home Assistant found on the network but nobody set
  up, and anything someone pressed Ignore on, is reported to Dispatch
  (`POST .../discovered`) -- a full snapshot when it changes and at least
  every six hours. Report only: nothing is set up or paired remotely.
- A 404 on either feature means a server that predates it, asked once per
  run, and never re-enrols the installation.

## [1.13.0] - 2026-12-12

### Added -- any device in any room, and real TV and light controls
- The house sends Dispatch a list of the devices a room panel can show or
  drive (`POST .../floorplan/entities`): lights (Hue rooms and zones marked as
  groups), TVs and other media players, scenes, switches, covers, locks,
  climate, and the temperature/motion/door kinds of sensor. Each entry says
  which integration provides it, the device's make and model and its area.
  Hidden, config and diagnostic entities are left out. It is a full snapshot,
  sent when it changes and at least every six hours, never every poll; a 404
  stops the list alone, never the floor plan deploys.
- A device the estimate never listed can be put in a room: Dispatch sends it
  as a correction under the reserved slug `added:<entity id>`, and the deploy
  places that entity in the named room. It survives a redeploy and is dropped
  and reported like any correction, and its device record says `via: added`.
- Room panel rows for TVs and other media players: power, volume down / mute /
  up, play-pause and the input list, each only when the player supports it.
  Lights get a brightness slider, warm-to-cool and six colour swatches when
  the light supports them, so a Hue bulb is fully controllable; a Hue room is
  a light and gets the same row. Scenes (Hue scenes included) get an Activate
  button. Card version 1.3.0.

## [1.12.0] - 2026-11-15

### Added -- the house's own areas, both ways
- The floor-plan deploy report now says which Home Assistant area each placed
  device's entity is in (`area`, `area_id` on every device record) and lists
  the house's area names (`areas`). Dispatch's room editor uses them to
  suggest a room for a device from where the homeowner already filed it, and
  to offer the house's own room names when a room is drawn.
- "Use these rooms as Home Assistant areas": a deploy that carries
  `area_sync: fill` files every placed entity that has no area into the area
  named after its room, creating the area if the house has none by that name;
  `area_sync: move` also refiles entities that are in another area. Only under
  enhanced permissions, checked on this client's own record as well as the
  server's. Entities are written, never devices, and an area is only created
  to put something in it. What changed rides the report as `area_sync`, and
  the homeowner's "Home 3D dashboard updated" notification says how many
  devices were filed and which areas were added.

## [1.11.1] - 2026-11-12

### Fixed -- Home Assistant OS updates finish
- An OS update no longer fails at confirm. `update.install` only writes the new
  OS to the spare slot; it takes effect on a host reboot. The run now reports
  the `restart` phase ("Rebooting"), asks the Supervisor to reboot the host,
  keeps its record, and reports `success` or `failed` on the boot that
  follows. The Supervisor's "already installed, reboot the system to activate
  it" is the same staged update and takes the same path when it names the
  run's target; another version fails without a reboot.
- At most one reboot per run: a host that comes back on the old version is a
  failed run, never a second reboot. A refused reboot request is reported
  failed, and a later reboot by hand still reports the run as installed.
- Confirmation reads the update entity's `installed_version` before the
  component inventory, which can lag it, and at boot waits up to five minutes
  for Home Assistant to load what is installed instead of failing off a
  source that has not loaded. It runs in the background, so setup is not held.

## [1.11.0] - 2026-11-11

### Added -- install when Dispatch says so
- A client release offered with `install: true` is now installed even when
  the installation's `auto_update` is off. Dispatch sets the flag when a
  technician pushes a release to this house, or the house holds a binding
  enhanced-permissions grant. Every safeguard still applies: the update
  window, a pinned target version, never reinstalling the same or an older
  version, signature verification against the pinned keys, and the
  boot-time confirmation. An older server sends no flag, which means no.

### Added -- latest versions in the component inventory
- Each component in the inventory may now carry `latest_version` when Home
  Assistant already knows the latest version: Core from its update entity,
  the OS, Supervisor and each add-on from Supervisor's `version_latest`, and
  community-store repositories from the version their own update entity
  shows. Sent even when it equals the running version, so Dispatch can tell
  "up to date" from "unknown"; omitted only when unknown. Integration rows
  never carry it. Nothing remote is asked.

### Added -- floor plan corrections from Dispatch
- A floor plan deploy may now carry `corrections` a technician made on
  Dispatch, keyed by the plan's device slug. They are stored as Dispatch's
  (`origin: dispatch`) and laid over the automatic placement exactly as a
  correction made in the house is. Each deploy that carries the map replaces
  all of Dispatch's earlier corrections; a correction made in the house with
  `assign_floorplan_device` is kept unless Dispatch corrected the same device,
  in which case Dispatch's wins. A deploy with no `corrections` at all (an
  older server) leaves every stored correction as it was. Corrections stored
  before this version count as made in the house.

## [1.10.0] - 2026-11-11

### Added -- ready for the Home Assistant Marketplace
- The integration now carries what the Marketplace catalog checks for: its own
  icon (`brand/icon.png`, `brand/icon@2x.png` -- Home Assistant 2026.3 and
  later serves it from there, so no separate brands submission is needed),
  runtime translations in `translations/en.json` (kept equal to
  `strings.json` by a test), a manifest in the order hassfest requires with an
  `integration_type`, and `hacs.json` now states the Home Assistant version it
  needs (2025.1). A GitHub workflow (`.github/workflows/validate.yml`) runs the
  catalog's two checks, HACS validation and hassfest, on pull requests to
  `main`, on pushes to `main` and on demand; it never runs on other branches.
- The README is rewritten for this version: what the integration does, how to
  install it from the Marketplace (or as a custom repository until it is
  listed), exactly what it sends, how consent works in plain words, and why
  signed self-update sits comfortably beside the Marketplace.
- `docs/technical/marketplace-submission.md`: what is left for the owner to do
  by hand to get listed.

### Added -- pair with a code
- Setting up the integration now asks for one thing: the pairing code your
  installer made for you in HA Dispatch (it looks like `ABCD-1234`). No server
  address, no secret. Case, spaces and the dash do not matter, and an `O`,
  `I` or `L` typed for a `0` or `1` is read the way it was meant. Once paired,
  the house appears in the installer's fleet, assigned to them. A code that
  has expired or been used says so in plain words: ask your installer for a
  new one. Your own server is still an option in Advanced Mode, with a
  pairing code or the registration secret.
- When your installer turns on hands-off configuration for you, your Home
  Assistant tells you: who turned it on, when, what it allows, and how to turn
  it off -- a link, or the new `revoke_enhanced_permissions` action. Once per
  grant, never repeated after a restart, and gone when it is turned off.

### Changed
- A request for hands-off configuration or remote access to your home no
  longer says "For how long: 60 minutes". Both stay on until you turn them
  off, and the request now says exactly that. Approving in Home Assistant is
  presented as the way to answer, because it now really grants on the server.
- Approving one of those standing requests no longer records a remote access
  session in the house. There is nothing to relay under one, and the house no
  longer holds a credential for it.

### Fixed
- hassfest, the Marketplace's integration check, refused the manifest and the
  translations. `aiohttp` and `cryptography` are no longer listed as
  requirements (Home Assistant ships both, and a custom integration may not
  declare them); `hassio` and `lovelace` are now declared as
  `after_dependencies`, because the integration asks the Supervisor and
  registers a dashboard resource; and the example server address in the
  advanced setup step moved out of the translation text into a placeholder.
  Tests now hold all three.
- Home Assistant 2026.11 replaced HACS with the built-in Marketplace, and the
  client was still looking for HACS. The component inventory sent no `hacs`
  rows, so Dispatch deleted them on the first report after the upgrade, and a
  self-update no longer corrected the installed version the store had on
  record, leaving it offering to overwrite a signed release. Both now use the
  Marketplace when it is loaded, keep the same `hacs` kind and slugs, and the
  client waits for it at start-up (`after_dependencies`).

## [1.9.1] - 2026-10-24

### Fixed
- Updates download again. GitHub now answers a release download with a
  redirect whose `content-security-policy` header is over 9 KB, longer than
  any header line aiohttp reads by default, so every self-update failed in
  the download phase ("Got more than 8190 bytes when reading") -- including
  the one that would have carried this fix. HA Dispatch now hands the house
  the address the redirect lands on, which is what let 1.9.0 install; this
  release also raises the download request's own header limits to 16 KB
  (`RELEASE_MAX_HEADER_BYTES`) so the house no longer depends on the server
  for it. The archive is still verified against the key pinned in the client
  before a byte of it is written.

## [1.9.0] - 2026-10-23

### Added -- your home, reachable from anywhere
- Remote access to your home now switches on end to end through HA Dispatch:
  the house fetches its certificate and relay token, dials the relay, and the
  homeowner signs in with the Home Assistant app they already have. Nothing to
  install, nothing to type into a terminal, nothing for a technician to do in
  the house. The house needs nothing but this update.
- The house tells its owner. When Dispatch turns remote access on, one
  persistent notification ("Remote access to your home is on") appears in the
  homeowner's own Home Assistant with the address to enter in the app, who
  turned it on (their installer under the permission they gave, or their own
  tap), the line "Your login stays yours: your Home Assistant password and
  two-factor, applied here", and the off-switch link. It is updated in place
  when the address changes and taken down when remote access is switched off.
  It appears only when Dispatch has something to announce: files placed by
  hand say nothing. There is no Repairs issue for this -- the notification is
  the surface and the consent page is the switch.

### Changed
- DNS-only mode. When Dispatch sends an empty `trusted_proxies` list (the
  phone talks straight to the relay, which copies bytes; TLS ends in the
  house) no `http.yaml` is written, `configuration.yaml` is not touched, and
  `http_block` is reported `not_needed`. An `http.yaml` written earlier on the
  proxied path is left where it is.

### Changed
- The plan's light no longer turns with the plan. Dispatch renders each floor
  once per display rotation, and the card swaps to the variant matching its
  own rotation. One image could not serve all four: a house has a tablet per
  floor, each with its own rotation, so the same plan is on a panel at 0 and a
  panel at 270 at the same moment. A deploy from before the variants existed
  has none, and then the card turns the single image exactly as it did.
- Backplate filenames are now parsed rather than split. `plan_Floor_1_90.png`
  was being read as a floor called `Floor_1_90`, which would have put an empty
  storey on the dashboard; a level key may itself contain underscores, so the
  rotation is what gets matched.

## [1.8.1] - 2026-10-21

### Added
- `rebuild_floorplan` service: redraw the Home 3D dashboard from the plan files
  this installation has already downloaded, asking HA Dispatch for nothing.
  What it is for is updating the client -- the dashboard on the wall is the one
  the OLD client drew, and picking up a new card, or a new way of naming rooms,
  should not mean waking the server and spending a consent on a change the
  house already holds every byte of. Until now a redraw only happened as a side
  effect of correcting a device's room, so the only way to get one was to
  pretend to move something; a deploy path should not rest on a side effect.

### Changed -- the plan reads like a home, not a survey
- Room names lose the sketch's sub-cell numbering before a homeowner sees
  them: "Master Bathroom #4" is drawn as "Master Bathroom". Display only --
  `name` is still the join key a device's room and an installer's correction
  are matched on, and renaming a key to make it pretty is the move this
  product forbids everywhere else. See `floorplan.py::room_display_name`.
- Cells the sketch cut out of one room fold into it: they lose their name chip
  and a tap on them opens the room's own panel, because tapping any corner of
  the master bathroom should open the master bathroom rather than an empty
  panel wearing the same name. A sub-cell that holds controls of its own is
  never folded -- that would put its devices where no tap could reach them.
- A room under 50 SF with no controls is drawn without a name chip. It stays
  tappable. A room WITH controls keeps its name however small it is, because
  the name is how you find the control.
- Measured on Paul Scott's house, the reference install: the first floor goes
  from 20 name chips colliding into an unreadable pile through the middle to
  11 that can all be read, and the second from 13 to 9. Every one of the 33
  rooms keeps its polygon and its tap.

## [1.8.0] - 2026-10-20

### Added -- the Home 3D plan is room-first now
- Tapping a **room** is the interaction: the floor greys out around it and a
  modal opens holding that room's own inventory -- a toggle for a light or
  switch, a setpoint for a thermostat, a reading for a sensor. The loose
  device icons scattered over the plan are gone; a room's inventory lives
  inside the room. This is the product's primary UI metaphor, in the
  customer's own words.
- A new custom Lovelace card, `<ayvra-room-plan>`, ships with the integration
  at `www/ayvra-room-plan.js` -- hand-written, dependency-free ES with no
  build step. Rooms are drawn as real SVG polygons over the plan render, so a
  tap lands inside the room's shape rather than its bounding box. The modal
  closes on Escape and on a tap outside it, and rooms are reachable by
  keyboard, because a wall tablet is touch-only but an installer's laptop is
  not. Every reading and toggle state is read from Home Assistant rather than
  guessed at locally.
- A room with nothing matched into it still renders and still taps: it opens
  a modal that says so, rather than quietly disappearing from the plan.
- The deploy copies the card beside the plan images and registers it as a
  Lovelace resource stamped with the client version, so a redeploy actually
  serves the new card instead of the browser's cached copy -- and re-points
  the one resource row rather than leaving a trail of them.

### Added -- the room in focus keeps its colours; the rest of the floor greys out
- Tapping a room now **desaturates and dims the rest of the plan** instead of
  covering it with a flat scrim, and the focused room is not treated at all --
  it looks exactly as it did before the tap, because what is drawn over the
  greyed floor is an untreated copy of the same backplate clipped to that
  room's own outline. The shape of the house stays readable around the room
  an installer is standing in, which a scrim takes away.
- The room's controls **sit on that dimmed backdrop**, as a sheet docked
  edge-to-edge to the side of the plan furthest from the room in focus, rather
  than a floating box in the middle that covers the room it belongs to. At 90
  and 270 degrees the sheet docks below or above instead, because that is
  where the space is.
- The transition is animated and is **skipped entirely** for a device asking
  for reduced motion; the end state is identical either way.
- **Every colour the card paints is now a CSS custom property derived from a
  Home Assistant theme variable**, so the plan follows the homeowner's light
  or dark theme instead of declaring its own. Room names became chips of
  theme ink on a theme surface: the thing behind them is a photographic render
  the card has never seen, and a glow over it is legible in one theme only.
  A theme can retune any of it -- `--ayvra-room-plan-grey`, `-dim`, `-veil`,
  `-accent` and the rest are documented in `docs/user/deployment.md`.

### Fixed
- The focused room's outline was drawn square and out of register with the
  room at every rotation: its `<svg>` is a replaced element and, with no width
  or height of its own, took the 1:1 ratio of its `viewBox` instead of the
  plan's box. Found by rendering the card in a headless browser and measuring
  the pixels, not by reading it.

### Added -- the plan can be turned to match the wall it is mounted on
- Each floor's view can be **rotated in quarter turns**, so an installer who
  has just mounted a tablet can walk up to it and orient the plan to the way
  they are facing instead of mentally flipping the image. A round rotate
  button on the plan steps 0 -> 90 -> 180 -> 270 clockwise.
- The choice is remembered **per panel**, in that browser, under
  `ayvra.room-plan.rotation.<dashboard>.<floor>` -- one tablet per floor, each
  oriented to its own wall, and turning one never moves another. A kiosk
  browser with site data blocked still rotates; it just forgets on reload.
- The angle a panel *starts* at comes from the import: `plan_rotation_deg` in
  each level's `plan_transform.json` entry (0/90/180/270, clockwise). Absent
  or malformed means no rotation, so every plan deployed before the field
  existed renders exactly as it did. A panel's own setting always wins over
  the default, and survives redeploys.
- Rotation turns the whole coordinate system, not just the picture: the
  backplate, the room outlines, the tap targets and the label anchors all live
  in one layer and turn as one transform, so they stay registered at every
  angle. At 90 and 270 the card's box inverts with the plan rather than
  letterboxing it, and room names are counter-rotated so they stay upright.

### Changed
- A device is placed by its **room**, not by its coordinates: a device the
  pipeline could not anchor to a point is still perfectly placeable, and one
  whose room is not on the floor being drawn is reported as
  `no_room_on_plan` (replacing `unplaced`) and left off, rather than being
  drawn at a guessed position.

### Added -- an installer can correct where a device sits, and it sticks
- The automatic placement is a best guess from an insurance estimate. A new
  `assign_floorplan_device` service lets an installer standing in the house
  put a device in the room it is really in, pin it to a specific entity when
  the automatic match got it wrong (or found nothing at all), or clear the
  correction and hand the device back to the matcher. The plan is redrawn
  immediately from the assets already on disk -- no round trip to Dispatch.
- Corrections survive a redeploy, which is the whole point: a deploy rebuilds
  the dashboard from freshly downloaded manifests, and corrections are laid
  over those *new* manifests. They are keyed by `ha_map.json`'s own device
  slug, the one identifier a redeploy cannot change -- not by list position
  (a fresh manifest reorders freely) and not by the entity the last deploy
  bound (which is exactly what a correction changes).
- Matching and corrections are two separate layers, so the deploy report can
  say which placements a human had to fix: an overridden device reports
  `override_room` or `override_entity`, and every record now carries
  `matched` (what the matcher concluded) alongside `bound` (what the plan
  shows) plus the correction that separated them.
- A correction whose device is no longer in the manifest, or whose room is no
  longer on the plan, is dropped, pruned from the store and reported with the
  deploy as `override_dropped`. Silently retaining dead corrections forever is
  how this becomes unmaintainable; silently discarding a live one is worse.

### Fixed — indoor temperature displays showed the outdoor temperature
- A Home 3D room's temperature readout could bind to any sensor in the house:
  `ha_map.json`'s `cls` reached the client and was then used only to pick an
  icon. It is now a real filter -- a device asking for a temperature only ever
  binds to an entity declaring that `device_class`, and an entity declaring
  none is not a match.
- An outdoor-derived reading can no longer satisfy an indoor room. The
  `weather` domain, and an outdoor word (outdoor, outside, exterior, ambient,
  roof, yard, garden, patio, deck, balcony) in an entity's id, friendly name
  or Area, rule it out. A house whose only temperature sensor was the weather
  integration's had that one outdoor value shown as every room's indoor
  temperature.
- The only-entity-in-its-domain rule now considers only eligible entities, so
  it still binds the house's single thermostat regardless of room but can no
  longer bind a per-room reading that the two filters above ruled out.
- A room with no indoor reading has its display left off the dashboard, never
  relabelled or filled with the outdoor value, and the deploy report now says
  which candidates were rejected and why (`wrong_device_class` with the class
  wanted and declared, or `outdoor` with the word that did it).

## [1.7.9] - 2026-10-09

### Fixed
- A backup stored only on a network share (a Supervisor backup mount such as a
  NAS) was reported without a checksum, because only `backup.local` and
  `hassio.local` were hashed. Every `hassio.*` agent is now streamed through
  the Supervisor, with this machine's copy preferred. Cloud copies are still
  never downloaded.
- A failure to checksum a backup is now logged as a warning naming the backup
  and its source, instead of at debug level, where nobody would see it.

## [1.7.8] - 2026-10-08

### Added — the house's screens, and connecting in seconds
- `poll_seconds` from `/access/pending` is honoured: where the homeowner's
  enhanced-permissions grant lets a Remote Screen open unasked, the agent
  checks every 10 s instead of every minute (hints under 5 s ignored).
- The companion-app and Fully Kiosk devices in the registry are reported to
  `/screen-devices`, so a technician can render the actual phone or wall
  panel. Model only for phones; a phone is usually named after a person.

### Added — backup reporting
- `backups.py` reports this installation's own backups to `/backups/batch`
  (from HA 2025.1): automatic-schedule backups as `automatic`, other full
  backups as `manual`. Size comes from the local copy, and a `sha256:`
  checksum is read from `backup.local` or `hassio.local`; cloud-only copies
  are never downloaded. Each backup is reported once, with the reported ids
  stored per installation. The first scan sends the newest 10 per slug.
  Scans run every 30 min, and on the next tick after a backup completes, in
  the background.

### Fixed
- Ending the last session cancelled a long-poll the server still held, and a
  session opened in the next 25 s had its first request lost: a screen took
  36 s to appear. The tunnel now stops gracefully.
- Work for a session the agent had not heard of yet was refused; it now
  refreshes the consent list first (at most every 2 s).
- Device registry reads use `async_entries_for_config_entry`; reading
  `registry.devices` as a mapping stops working in HA 2027.9.

## [1.7.7] - 2026-10-07

### Added — Remote Screen

Dispatch can now render this house's own Home Assistant frontend in a
headless browser on its side, so a technician sees and uses the real
dashboards at a chosen device size. The agent carries it:

- a `screen` scope with its own local policy (frontend reads, never `/auth`
  or the raw socket; writes only to `/api`), served with the admin user;
- `screen.py`: one loopback WebSocket per screen session, frames pumped over
  the existing outbound poll, the browser's placeholder token swapped for
  ours so a real credential never leaves the house;
- screens opened under standing enhanced permissions are learned from
  `active` on `/access/pending`, announced to the homeowner, and ended when
  the server stops listing them.

Verified end to end against HA core 2026.9.4 and a local Dispatch.

## [1.7.6] - 2026-10-06

### Added — the deploy report says what happened to every device

The first real deploy put no device icons on the plan, and the only way to
learn why was a log on a house nobody could reach. Now the matcher records a
decision for every device in the estimate — bound to which entity and by
which rule, or skipped and why (`no_shared_word`, `no_entities`, `unplaced`,
`no_floor`, …) — together with up to ten of the entity ids the house actually
has in that domain. The list rides along with the `done` report to Dispatch
and is shown on the installer's Floor plan tab, so "why no icons" is answered
from the screen, under the permission the homeowner already gave for the
deploy itself. Across a report, the candidate lists amount to the house's
entity list, which is the input the matching rules have been waiting on.

## [1.7.5] - 2026-10-06

### Fixed — HACS no longer offers to "update" a self-updated install to an older release

An installation set up through HACS has two things that believe they own
`custom_components/ha_dispatch_client`: HACS, which recorded the version it
downloaded, and this integration's signed self-updater, which has replaced the
files several times since. HACS never re-reads the files, so on the first real
house it showed v1.5.1 installed with an "update" to v1.7.2 while 1.7.4 was
actually running — and taking that offer would have overwritten a signed
release with HACS's own download of an older one.

The updater now tells HACS what is on disk, through HACS's live repository
record (never its storage files): after every swap, before the restart, and
once at every start-up for an installation that drifted before this existed.
HACS's "latest" is also corrected when it is older than what is running, until
HACS next fetches the truth. Strictly best-effort: no HACS, a HACS that does
not manage this integration, or a HACS shaped differently all mean nothing
happens. A fork under another repository name is still found, by domain.

## [1.7.4] - 2026-10-05

### Changed — the Home 3D dashboard is one view per floor, and no longer carries the 3D model

What the first real deploy taught: a homeowner on a wall tablet wants to tap
a floor, not scroll a stack, and the 3D model was tens of megabytes onto
their SD card for a card nobody looked at.

- **One Lovelace view per floor.** Each floor is its own panel view, titled
  with the level name the renderer now writes into `plan_transform.json`
  ("1st Floor"), ordered lowest floor first by elevation. The dashboard's
  `url_path` is unchanged, so the live registration path from 1.7.3 is
  untouched.
- **The GLB is never downloaded and the angled hero render is no longer
  required.** Only `hotspots.json` and `ha_map.json` are required; the
  per-floor plan renders are what the dashboard is built on. The hero render
  is still fetched best-effort as a floor's image of last resort for a job
  from before per-floor plans existed. `FLOORPLAN_MAX_ASSET_BYTES` shrinks
  from 200 MB to 50 MB accordingly.

### Fixed — a real house showed no device icons at all

`ha_map.json`'s devices are named after insurance-estimate rooms; the house's
entities are named after hardware ("Hue lamp 3"), so nothing matched. Three
changes, none of which ever guesses an entity id:

- A domain with exactly one entity in the whole house binds it regardless of
  room — the one `climate` entity *is* the thermostat.
- The Area an entity (or its device) is filed under now counts as a room
  word alongside its name and entity id.
- Every match decision is logged at INFO with its reason, so the next deploy
  that shows nothing can be read off that house's log instead of guessed at.

## [1.7.3] - 2026-09-29

### Fixed — the Home 3D dashboard needed a Home Assistant restart to appear

Found on the first real deploy: 1.7.2 wrote the dashboard straight into
Lovelace's storage files, which Home Assistant only reads at startup, so the
dashboard (and any redeploy onto it) stayed invisible until a restart. Deploys
now create or update the dashboard through Home Assistant's live dashboards
collection and save its content through the live dashboard, exactly as the UI
does, so it appears in the sidebar at once and an open dashboard refreshes in
place. If those live objects ever cannot be reached, the old storage write is
kept as a fallback and the deploy notification says a restart is needed.

## [1.7.2] - 2026-09-29

### Added — floor plan deploy: the Home 3D dashboard

- **`floorplan.deploy` command.** With the homeowner's enhanced permissions
  opt-in granted on the Dispatch side, the installer can push a rendered floor
  plan to this Home Assistant without a per-deploy prompt. The client downloads
  the render assets into `/config/www/ha_dispatch/floorplan/` and creates or
  updates a storage-mode **Home 3D** dashboard, then raises an informational
  persistent notification saying what was deployed.
- **Tablet-first layout.** One panel view: the 3D hero render on top, then a
  top-down plan per floor. Devices are placed with the exact plan-to-pixel
  transform the renderer writes (`plan_transform.json`), use domain-appropriate
  icons, and are bound to real entities; devices with no matching entity are
  skipped rather than drawn as dead glyphs. Older jobs without a transform fall
  back to the previous approximation.

## [1.7.1] - 2026-09-21

### Fixed — remote updates called a service that no longer exists

Validating 1.7.0 against a real supervised Home Assistant 2026.6.4, before any
customer ran an update through it, turned up two faults that would each have
failed a run outright:

- **Add-on updates called `hassio.addon_update`, deprecated in Home Assistant
  2024.11** (core PR #127927) in favour of the update entity. Every add-on update
  would have failed at the apply phase on any recent core. Add-ons now install
  through `update.install` like everything else, with the entity resolved from
  the Supervisor slug in its icon URL — the only place the slug appears on the
  entity, and stable where a user-editable friendly name is not.

- **The target version was sent unconditionally.** `UpdateEntityFeature.SPECIFIC_VERSION`
  is bit 2 of `supported_features`: Core reports 15 and the OS 11, both including
  it, but an add-on reports 29, which does not. Sending `version` to an entity
  that does not support it fails the run, so the bit is now checked and an add-on
  installs whatever the Supervisor has.

### Changed

- A backup now reports the **slug** the Supervisor returns rather than the name
  we asked for, so the receipt names a restore point that is unambiguous even if
  two runs chose the same name. A core that refuses `return_response` falls back
  to the name.

Seven new tests pin both call shapes against the attribute values read off a
real 2026.6.4 system. Suite green at 141.

## [1.7.0] - 2026-09-21

The other half of consent-gated remote updates. The HA Dispatch server can now
plan a Core, OS or add-on update, gate it behind the fleet's risk verdict, and
ask the homeowner to consent to that specific version change. The client had no
code to carry one out. This ships it.

### Added — consent-gated remote updates

- **The client installs consented updates.** Once the homeowner has agreed to a
  specific update on the consent page, the server offers the run to this agent.
  `HADispatchUpdates` polls for it on the same cadence as remote access, takes a
  pre-update backup, applies the update against the local Supervisor, and reports
  every phase back — `started`, `backup`, `apply`, `confirm`.

- **It reports before it touches anything.** As with a client self-update, the
  `started` report lands before the backup or the apply. An installation that
  reports it began a Core update and then goes silent has told us the update
  broke it — which no failure report from a restarted box could.

- **It confirms across the restart it causes.** A Core or OS update reboots Home
  Assistant mid-run and kills this process. The run's target is persisted before
  the apply, and on the next boot the agent confirms `success` or `failed` by
  comparing what is now installed to what was asked for.

- **Consent stays the server's to enforce.** The agent never re-checks it: a run
  only appears once consent is granted and disappears the moment it is revoked,
  denied or expires. There is no path here that updates Home Assistant without a
  technician plan and a homeowner's deliberate consent.

- The Supervisor calls (backup, apply) are isolated behind `SupervisorUpdater`,
  the one seam that needs a real supervised system; the run orchestration is
  fully covered by 17 new tests. Design in `docs/technical/remote-updates.md`.

## [1.6.0] - 2026-09-19

Two halves of the same gap. The server had already built consent-gated
remote access and the component inventory pipeline; the client had no code
for either, so requests were never surfaced to anybody and the Components
tab was empty for every installation. Both are shipped here, together.


### Added — consent-gated remote access

- **The client finally receives consent requests.** The server has been able to
  ask an installation for remote access for some time. The client had no code
  for it at all -- no poll, no prompt, no way to answer -- so every request sat
  waiting for a decision that Home Assistant was never going to ask anybody
  for. That is why "the client never gets consent requests".

  A pending request is now surfaced two ways, both inside Home Assistant:

  - a **persistent notification** carrying who is asking, why, what they will
    be able to do, and for how long;
  - a **fixable Repairs issue** whose repair flow is a native **Approve /
    Decline** dialog.

  `scope_description` is shown verbatim. The server writes it for a homeowner
  on purpose, and rewording it into technical language would defeat the point
  of asking. The customer never has to leave Home Assistant to decide.

  A request that leaves the pending list -- answered here, answered on the web
  consent page, or simply expired -- has its notification *and* its Repairs
  issue cleared on the next poll. A prompt for a request that is already dead
  is worse than no prompt: it teaches people that these prompts mean nothing.

- **An off-switch that works.** While a session is live there is a one-tap
  **End remote access** entry in Repairs, a `revoke_access` service, and the
  server's own consent page. A consent model without a working off-switch is
  theatre.

- **The tunnel.** Consent alone would grant a session that then does nothing,
  so the transport half shipped with it. The client long-polls for requests the
  server has already authorised, runs them against the local Home Assistant,
  and posts the responses back -- concurrently, because the technician is
  waiting on the whole batch. Every connection is outbound; no port is opened.

  Local requests authenticate as a Home Assistant **system user** minted
  through `hass.auth`, which is the mechanism Home Assistant sanctions for an
  integration calling the local API. Which user depends on the granted scope:
  `diagnostic` gets the read-only group, so a read-only session is
  *technically* incapable of changing anything rather than merely promised not
  to; `maintenance` and `full` get admin, which is what those scopes were
  granted for. A session with no consent on record gets nothing. Both users are
  created lazily, so an installation that only ever grants diagnostic access
  never has an admin credential on it. On top of the server's scope check, the
  client relays only `/api/` paths, refuses streaming endpoints, and refuses
  responses over 2 MB.

- **`binary_sensor.ha_dispatch_remote_access_requested`** -- on while somebody
  is waiting for an answer, with the pending requests and live sessions as
  attributes, so the prompt can be routed to a phone or a speaker instead of
  waiting to be noticed.

- Two services: `respond_to_access_request` and `revoke_access`. A service call
  carries the calling user's id, so the audit receipt names who agreed rather
  than saying "somebody".

### Changed — consent-gated remote access

- Live sessions are persisted through Home Assistant's storage helper and
  restored on setup. Restarting Home Assistant is one of the main reasons to
  grant *maintenance* access in the first place, so losing the session across
  the restart would break the feature exactly when it is being used.

- `tests/conftest.py` gained stubs for `persistent_notification`,
  `issue_registry`, `repairs`, `binary_sensor`, `data_entry_flow`,
  `entity_platform`, `network`, `CoordinatorEntity` and `dt.parse_datetime`.
  The notification and issue stubs record what they were told, so the tests
  assert on what the customer actually sees rather than on a call count.

### Notes — consent-gated remote access

- A 404 from any `/access/` path means *this server has no remote access*, not
  that the installation has vanished. It maps to `RemoteAccessUnavailable` and
  never to `InstallationGoneError`: the existing re-enrolment handler would
  otherwise re-register a perfectly healthy installation once a minute, forever.

- A request that disappears from the pending list between two polls was either
  granted or declined on the web consent page, and nothing available to the
  client tells the two apart. The tunnel runs for the window that session could
  occupy -- the server only queues work for a genuinely active session, so
  polling for one that is not costs an idle connection -- but no "access is
  active" prompt is raised for it. Claiming access is live when the customer
  may have just declined it is the same lie as leaving a dead request on
  screen.


### Added — component inventory

- **The client reports what it is running.** The server has had a component
  inventory endpoint, a reconciliation service, a transition ledger and an
  update-risk scorer for some time. The client had never posted a single
  inventory, so the dashboard's Components tab was empty for every
  installation and the risk pipeline had nothing whatsoever to score.

  Every report now carries Home Assistant core, the OS and Supervisor where
  they exist, every Supervisor add-on, every integration with a config entry
  plus every custom integration on disk, and everything HACS has downloaded.

  A whole kind being absent is normal rather than an error -- most
  installations are Core-only, with no Supervisor, no add-ons and no HACS --
  so each source degrades on its own. An unavailable Supervisor helper, a HACS
  that rearranged its internals, or a manifest that will not load costs that
  one source and nothing else.

- **`POST /api/v1/installations/{id}/components`** in the API client, driven by
  `coordinator.async_report_components()`.

### The three rules, all of which are load-bearing

- **Full snapshot, never a delta.** The server retires anything absent --
  omission *is* removal, there is no "deleted" flag. An agent that sent only
  what changed would retire almost the entire inventory on its second report,
  and an agent that skipped a poll would leave it permanently wrong. So
  `components.py` keeps no memory of the previous report: there is nothing to
  diff against, deliberately.

- **Slugs are stable, because they are half a component's identity.** Every
  one is a Home Assistant identifier the user cannot rename -- the integration
  domain, the Supervisor add-on slug, the HACS repository. The config entry
  *title* is used for nothing at all: it is user-editable, and an integration
  with two entries has two of them, so slugging on it would turn one Hue
  integration into two components and retire one of them next poll. A slug
  that moves reads as one component being removed and another installed, which
  corrupts both the change timeline and the risk evidence.

- **`failing` is set only where Home Assistant knows.** A config entry in a
  failed setup state, or an add-on Supervisor could not start. A *stopped*
  add-on is explicitly not a failure: people stop add-ons on purpose, and
  calling that a fault would blame the last upgrade for a deliberate act --
  fleet-wide, for everybody about to install that version. The
  failed-config-entry set is now shared with health reporting, so that
  judgement has one definition rather than two that drift.

A built-in integration ships no manifest version, so it is reported with a
name and no version. Inventing one -- the core version, say -- would put a
fabricated transition into the fleet's evidence.

### Cadence

- Reported on the first coordinator tick after a restart, then every **30
  minutes**. Deliberately not on the 60 s metrics poll: versions change
  rarely, the server's attribution window is two hours wide, and reporting on
  every poll would cost bandwidth without improving the signal.

- **Forced immediately after a self-update**, on both paths. The transition is
  what opens that observation window, so a version discovered half an hour
  late gets credited with half an hour of unrelated faults. The restart path
  reports from `async_confirm_pending()`, which runs before the coordinator's
  first refresh and so replaces that tick's report rather than adding to it.
  The no-restart path (`restart_after_update: false`) reports as soon as the
  files are swapped, since nothing else would notice for half an hour.

- A report that fails to send does not stamp the clock, so the next tick
  retries rather than waiting out the full interval on a transport blip.

### Limits

- Truncated to **750** entries client-side -- under the server's 800 retained
  and far under its 2000 hard limit -- so a very large installation loses rows
  somebody chose for it to lose. Platform first, then everything carrying a
  version sorted by `kind:slug`, then everything without one. A versionless
  row contributes nothing to the transition ledger, so it is the right thing
  to lose. The sort matters as much as the bands: an unstable cut would retire
  and reinstate the same components forever.

- Over-long names and versions are trimmed rather than sent whole, so one bad
  field cannot cost the whole report a 422.

### Changed — component inventory

- Inventory reporting never takes anything else down with it. A collection
  failure is logged and the report skipped; metrics and health still go out.
- `health._FAILED_ENTRY_STATES` is now `health.FAILED_ENTRY_STATES`, shared
  with component reporting.
- `tests/conftest.py` gained stubs for `homeassistant.components.hassio` --
  answering the way a Core-only installation does, because that is the
  majority case and the one most likely to be got wrong -- and for
  `loader.async_get_integrations` / `async_get_custom_components`.

## [1.5.2] - 2026-09-19

### Changed

- Version bump only. This release exists to exercise the self-update path
  end to end: 1.5.1 is the first build that pins a signing key, so it is the
  first that can verify anything, and 1.5.2 is therefore the first release any
  installation can actually install by itself.

  There is no code change. Saying so plainly is better than inventing one —
  the thing under test is the delivery mechanism, not the payload.

## [1.5.1] - 2026-09-19

### Added

- **A release signing key is now pinned.** `RELEASE_SIGNING_KEYS` carries
  `hadc-2026-01`, so the client can verify releases signed by the release
  pipeline. Until now the dict was empty and every install failed closed at
  verification, which was the correct default but meant self-update did
  nothing.

  **This release cannot install itself.** A release is verified by the key
  pinned in the client that is *already running*, and 1.5.0 pinned none. So
  1.5.1 has to be deployed the old way — `deploy.sh`, HACS, or a manual copy —
  on every installation. From 1.5.2 onwards self-update works, because by then
  the running client holds the key.

### Changed

- `tests/test_updater.py` no longer asserts that no key is pinned; it asserts
  that whatever *is* pinned is a well-formed 32-byte Ed25519 public key, and
  that a signature from a different keypair is still rejected. The original
  assertion was right while the repo shipped no keys and became wrong the
  moment a real one existed, but the risk it guarded — a truncated or
  mistyped key failing closed on the whole fleet at once, only at install
  time — is unchanged.

## [1.5.0] - 2026-09-17

### Added

- **The client can now update itself.** Until now the only way to change the
  version on an instance was `deploy.sh` over SSH, one host at a time, and the
  server had no idea which version any installation was running. A fleet tool
  that can observe every instance but ship none of them a fix is half a tool.

  - `client_version` is now sent on registration and on every status heartbeat,
    read from the manifest actually on disk rather than a constant, so it stays
    honest after an update.
  - A Home Assistant `update` entity surfaces available client releases at
    **Settings → Updates**, with release notes and install progress.
  - `updater.py` downloads, verifies, validates, and installs a release, then
    restarts Home Assistant.
  - New `install_update` service for driving the same install from an
    automation.
  - The server can push `auto_update`, `target_version`, `update_window`,
    `update_channel`, and `restart_after_update` through the existing
    `desired_state` channel. `auto_update` defaults to off.

  **Releases must be signed.** The client verifies an Ed25519 signature against
  a public key pinned in `const.py`; the Dispatch server never holds that key.
  Installing an update is remote code execution on the user's machine, so the
  server is allowed to decide *whether* and *when* to offer one, and never
  *what code runs*. An attacker who fully owns the server can still serve
  nothing but releases we signed.

  `RELEASE_SIGNING_KEYS` ships **empty**, so self-update is inert until a key is
  deliberately pinned — every install fails closed at verification. Shipping a
  placeholder key nobody controls the private half of would be worse than
  shipping none.

  Before the swap, the archive is checked for path traversal, absolute paths,
  symlink members, a wrong domain or version, a missing manifest, and runaway
  expansion — all while the working copy is still untouched. The previous
  version is kept as a backup outside `custom_components/`, where Home
  Assistant's loader will not mistake it for a second integration.

  **There is no automatic rollback**, and this is a known limitation rather than
  an omission: a release that fails to import takes its own recovery code down
  with it. Mitigations are hard pre-swap validation, a retained backup, staged
  rollouts, and the server noticing an instance that reports `started` and then
  goes quiet. See `docs/user/updating.md` for the manual recovery steps.

- `hacs.json`, so the integration can be installed and updated through HACS. The
  release archive is the same artifact either way.
- `scripts/release.sh` builds and signs a release; `scripts/generate_signing_key.py`
  creates a keypair and prints the `const.py` entry.
- `tests/test_updater.py` — 37 tests over signature verification, archive
  validation, and the directory swap, including the mid-swap failure that has to
  leave a working integration behind.
- `tests/conftest.py` — shared Home Assistant stubs. The per-module stub sets
  had reached the point where collection order decided whether they worked.

### Changed

- `cryptography>=41.0.0` added to `manifest.json` requirements. It ships with
  Home Assistant core, so this normally resolves as already-satisfied; it is
  declared so a thin install fails loudly rather than silently. The updater
  imports it lazily, so a missing copy means "updates do not work" rather than
  "the integration does not load".

### Known limitations

- Self-update does nothing until a signing key is pinned **and** the server
  learns to serve the `client_release` payload. The server side is designed in
  `docs/technical/self-update.md` but not built.
- The download path, the restart, and boot-time confirmation have no automated
  coverage — they need a running Home Assistant. Exercise them on a canary
  instance before enabling `auto_update` anywhere that matters.
- HACS and self-update both write the same files. Keep `auto_update` off on
  HACS-managed instances; pick one route per installation.

## [1.4.0] - 2026-09-17

### Fixed
- **The integration no longer has to be deleted and re-added after a server
  reset.** A rejected bearer token was caught as a generic
  `aiohttp.ClientError`, turned into `UpdateFailed`, and retried forever. Since
  the client had no way to obtain a new token, manual deletion in Home Assistant
  was the only cure -- needed every time the server's database was rebuilt.

  A 401 on an authenticated endpoint now raises `InstallationAuthError`, which is
  deliberately *not* an `aiohttp.ClientError`: a rejected token is not a
  transient network fault and must not be retried indefinitely. The coordinator
  catches it and re-enrols automatically, persisting the new installation id and
  token to the config entry so they survive a restart.

  Covers both failure shapes. A 404 is the more common one: Laravel resolves the
  route model before the auth middleware runs, so an installation whose record
  was removed -- or a database that was rebuilt, renumbering ids -- answers 404
  regardless of the token presented. `InstallationGoneError` subclasses
  `InstallationAuthError` so one handler covers both.

  Re-enrolment reuses the stored `client_id`, which is this installation's stable
  identity. If the server still holds that id -- record present, token stale --
  registration is refused with a 422, and a fresh id is generated instead
  (`ClientIdTakenError`).

  The cycle that triggered re-enrolment still reports failure rather than
  retrying inline, so a persistently failing server cannot spin.

### Changed
- The registration secret is now stored in the config entry. Unattended
  re-enrolment needs it, and it was previously discarded after setup.

### Notes
- Re-enrolment is refused, loudly, if the stored secret is missing or wrong;
  reconfigure the integration in that case. Nothing is persisted on failure.

## [1.3.0] - 2026-08-09

### Added
- Home Assistant health signal reporting (`health.py`), sent alongside metrics:
  - Unavailable entities, with per-entity detail
  - Entities that have gone quiet relative to their own reporting cadence, based
    on `last_reported` rather than `last_changed`
  - Config entries in a failed or retrying state
  - Battery levels, split into low and critical bands
  - Automations that are disabled or unavailable
- Server-controlled thresholds via `desired_state`: `stale_entity_hours`,
  `battery_low_percent`, `battery_critical_percent`
- Unit tests for health classification (`tests/test_health.py`), which stub the
  handful of Home Assistant symbols involved rather than requiring a full install

### Added (registration secret)
- `register_installation()` accepts a `registration_secret`, sent as the
  `X-Registration-Secret` header. Internet-facing servers require one: registration
  is the only unauthenticated endpoint and it issues a bearer token.
- New optional "Registration Secret" field in the config flow. A rejected secret
  raises `RegistrationSecretError` and surfaces as its own error message, rather
  than being reported as a connection failure.
- Leave the field blank for servers on a trusted network with no secret configured.

### Changed
- `api_client.submit_metrics()` accepts an optional `health` payload. The key is
  omitted entirely when collection fails, which the server reads as "not
  reported" and so leaves existing health state untouched. An empty payload
  would instead mean "everything recovered".

### Notes
- Backward compatible. A server without the health migration ignores the extra
  key and continues accepting metrics as before.
- Item detail is capped at 500 per report. Rollup counts are sent separately and
  are not derived from that list, so they stay accurate during a mass outage.

## [1.2.2] - 2025-11-17

### Changed
- domain fix


## [1.2.1] - 2025-11-16

### Changed
- Fixed Hostname bug


## [1.2.0] - 2025-11-17

### Added
- **Alert API Integration** - Full support for server's Alert API
  - Added `submit_alert` service for structured alert submission
  - Added `resolve_alert` service to resolve alerts by type
  - Added `submit_alerts_batch` API method for batch alert submission
  - Alert deduplication support (server prevents duplicate alerts)
  - Proper alert context with JSON data fields

### Changed
- **Updated `trigger_alert` service** - Now uses Alert API directly instead of metrics
  - Submits structured alerts with severity, type, title, message, context
  - Single alerts: `disk_low`, `cpu_high`, `memory_high`
  - Batch submission when `alert_type: all` is used
  - More explicit logging of alert IDs and actions

### Technical Details
- Added 3 new methods to `api_client.py`:
  - `submit_alert()` - Submit single alert
  - `submit_alerts_batch()` - Submit up to 100 alerts
  - `resolve_alert()` - Resolve alerts by type
- Updated service schemas, services.yaml, and strings.json
- Alerts now follow server's expected structure with proper field validation

## [1.1.1] - 2025-11-16

### Changed
- Testing

## [1.1.0] - 2025-11-16

### Fixed
- **Service Registration** - Fixed critical issue where services weren't appearing in Home Assistant
  - Services now register once per domain (not per config entry)
  - Added `setup_services()` function with duplicate check
  - Added `get_coordinator_for_service()` helper for dynamic coordinator access
  - Added `teardown_services()` for proper cleanup
  - Pattern now matches professional integrations (meross_lan, mqtt, zha)

### Added
- **Unified Deploy Script** - Single `deploy.sh` script handles both install and updates
  - Auto-detects install vs update
  - Creates automatic backups before updates
  - Comprehensive verification
  - Smart restart prompt
  - Version tracking

### Changed
- Consolidated 15+ deployment scripts into one unified `deploy.sh`
- Added VERSION file for tracking releases
- Updated manifest.json to reflect version

### Documentation
- Added DEPLOY_README.md for deployment guide
- Added FIX_SUMMARY.md explaining the service registration fix
- Added ANALYSIS_COMPLETE.md with detailed analysis
- Added cleanup_old_scripts.sh for removing obsolete scripts

## [1.0.0] - 2025-11-15

### Added
- Initial release
- Client registration with HA Dispatch server
- System metrics collection (CPU, memory, disk, uptime)
- Configuration polling and application
- Status reporting
- 4 debug services:
  - `send_test_metrics` - Send test metrics with custom values
  - `trigger_alert` - Trigger alerts for testing
  - `force_update` - Force immediate update
  - `send_custom_metric` - Send custom metrics
- Sensor entities for status display
- Config flow for easy setup
- Bearer token authentication

### Known Issues
- Services not appearing in Developer Tools (fixed in 1.1.0)
