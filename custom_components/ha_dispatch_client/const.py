"""Constants for HA Dispatch Client integration."""

DOMAIN = "ha_dispatch_client"

# Configuration keys
CONF_SERVER_URL = "server_url"
CONF_INSTALLATION_ID = "installation_id"
CONF_ACCESS_TOKEN = "access_token"
CONF_CLIENT_ID = "client_id"
CONF_REGISTRATION_SECRET = "registration_secret"

# Onboarding starts with a pairing code made by the installer in Dispatch, so
# the homeowner's config flow asks for that and nothing else. A lab or a
# self-hosted Dispatch uses the advanced path, which still takes a URL.
CONF_PAIRING_CODE = "pairing_code"
DEFAULT_SERVER_URL = "https://app.hadispatch.app"

# Pairing code shape, shared with the server: 8 characters of Crockford base32,
# shown as XXXX-XXXX. Normalised identically on both sides before it is
# compared -- see pairing.py::normalize_pairing_code.
PAIRING_CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PAIRING_CODE_LENGTH = 8
# The one 422 body that means "that code is no good" (wrong, expired or used).
PAIRING_CODE_INVALID_ERROR = "invalid_pairing_code"

# Default values
DEFAULT_SCAN_INTERVAL = 60  # seconds
DEFAULT_NAME = "HA Dispatch"

# Health signal thresholds. Overridable from the server via desired_state.
DEFAULT_STALE_ENTITY_HOURS = 24
DEFAULT_BATTERY_LOW_PERCENT = 20
DEFAULT_BATTERY_CRITICAL_PERCENT = 5

# Domains worth checking for staleness. Restricted to things that report on a
# cadence -- a scene or an input_boolean legitimately never changes on its own,
# so flagging those as stale would be pure noise.
STALE_CANDIDATE_DOMAINS = frozenset({"sensor", "binary_sensor"})

# Must stay at or under the server's retention cap. The server keeps the first
# 500 items and drops the rest; rollup counts are sent separately, so they stay
# accurate even when detail is truncated.
HEALTH_ITEM_CAP = 500

# Health item types. These strings are a wire contract with the server -- see
# InstallationHealthItem::TYPES. Unknown types are rejected with a 422.
HEALTH_TYPE_UNAVAILABLE_ENTITY = "unavailable_entity"
HEALTH_TYPE_STALE_ENTITY = "stale_entity"
HEALTH_TYPE_FAILED_INTEGRATION = "failed_integration"
HEALTH_TYPE_LOW_BATTERY = "low_battery"
HEALTH_TYPE_DISABLED_AUTOMATION = "disabled_automation"
HEALTH_TYPE_UNAVAILABLE_AUTOMATION = "unavailable_automation"
# Not a fault in a device: a configuration the house has while its Remote UI is
# on. Dispatch's HealthSignalService drops any type it does not list, so this
# string has to be added to InstallationHealthItem::TYPES over there.
HEALTH_TYPE_REMOTE_UI_LOCKOUT_OFF = "remote_ui_brute_force_protection_off"

# API endpoints
API_REGISTER = "/api/v1/installations/register"
API_STATUS = "/api/v1/installations/{installation_id}/status"
API_CONFIG = "/api/v1/installations/{installation_id}/config"
API_METRICS = "/api/v1/installations/{installation_id}/metrics"
API_METRICS_BATCH = "/api/v1/installations/{installation_id}/metrics/batch"
API_COMPONENTS = "/api/v1/installations/{installation_id}/components"
API_CLIENT_UPDATE = "/api/v1/installations/{installation_id}/client-update"
API_ACCESS_PENDING = "/api/v1/installations/{installation_id}/access/pending"
API_ACCESS_RESPOND = "/api/v1/installations/{installation_id}/access/{session_id}/respond"
API_ACCESS_REVOKE = "/api/v1/installations/{installation_id}/access/{session_id}/revoke"
API_ACCESS_POLL = "/api/v1/installations/{installation_id}/access/poll"
API_ACCESS_EXCHANGE = (
    "/api/v1/installations/{installation_id}/access/exchanges/{request_id}/respond"
)
# Remote Screen: WebSocket frames from this Home Assistant, for the browser
# Dispatch is rendering the customer's frontend in.
API_ACCESS_FRAMES = "/api/v1/installations/{installation_id}/access/frames"
# The screens this house uses, so a technician can render the real device.
API_SCREEN_DEVICES = "/api/v1/installations/{installation_id}/screen-devices"
API_UPDATES_PENDING = "/api/v1/installations/{installation_id}/updates/pending"
API_UPDATES_REPORT = (
    "/api/v1/installations/{installation_id}/updates/{run_id}/report"
)
# The installation's own backups -- not the pre-update ones a run takes.
API_BACKUPS_BATCH = "/api/v1/installations/{installation_id}/backups/batch"
API_FLOORPLAN_PENDING = "/api/v1/installations/{installation_id}/floorplan/pending"
API_FLOORPLAN_REPORT = (
    "/api/v1/installations/{installation_id}/floorplan/{id}/report"
)
# The house's controllable devices, for Dispatch's room editor (catalog.py).
# Under /floorplan/ but a 404 here is EntityCatalogUnavailable, never
# FloorplanUnavailable: a server that takes deploys but predates the catalog
# must not lose its deploys over it.
API_FLOORPLAN_ENTITIES = "/api/v1/installations/{installation_id}/floorplan/entities"
# Remote UI: the homeowner's own way in, through the Dispatch relay. A 404 on
# any of these means the server predates the feature (RemoteUiUnavailable),
# never that the installation is gone. 'enabled: false' is a 200.
API_REMOTE_UI = "/api/v1/installations/{installation_id}/remote-ui"
API_REMOTE_UI_CSR = "/api/v1/installations/{installation_id}/remote-ui/csr"
API_REMOTE_UI_TOKEN = "/api/v1/installations/{installation_id}/remote-ui/token"
API_REMOTE_UI_STATUS = "/api/v1/installations/{installation_id}/remote-ui/status"
# Enhanced permissions ("Hands-off remote configuration"): what the server has
# on record, and the homeowner's off-switch from inside Home Assistant. A 404
# means the server predates the feature (EnhancedPermissionsUnavailable),
# never that the installation is gone.
API_ENHANCED_PERMISSIONS = (
    "/api/v1/installations/{installation_id}/enhanced-permissions"
)
API_ENHANCED_PERMISSIONS_REVOKE = (
    "/api/v1/installations/{installation_id}/enhanced-permissions/revoke"
)
# What Home Assistant found on the network but nobody set up (discovery.py).
# Report only. A 404 means the server predates the feature
# (DiscoveryUnavailable), never that the installation is gone.
API_DISCOVERED = "/api/v1/installations/{installation_id}/discovered"
# Managed automations (automations.py): the desired state, and what the house
# did with it. A 404 means the server predates the feature
# (AutomationsUnavailable), never that the installation is gone.
API_AUTOMATIONS = "/api/v1/installations/{installation_id}/automations"
API_AUTOMATIONS_STATUS = "/api/v1/installations/{installation_id}/automations/status"

# --- Component inventory ----------------------------------------------------
# Full design: docs/technical/component-inventory.md

# Component kinds. These strings are a wire contract with the server -- see
# InstallationComponent::KINDS. An unknown kind is rejected with a 422.
COMPONENT_KIND_CORE = "core"
COMPONENT_KIND_OS = "os"
COMPONENT_KIND_SUPERVISOR = "supervisor"
COMPONENT_KIND_ADDON = "addon"
COMPONENT_KIND_INTEGRATION = "integration"
COMPONENT_KIND_HACS = "hacs"

# Slugs for the three components there is only ever one of.
COMPONENT_SLUG_CORE = "core"
COMPONENT_SLUG_OS = "os"
COMPONENT_SLUG_SUPERVISOR = "supervisor"

# The entity Home Assistant uses to offer a newer Core. Its state is "on" when
# one is available and its `latest_version` attribute names it; that is where
# the Core row's `latest_version` comes from.
COMPONENT_CORE_UPDATE_ENTITY = "update.home_assistant_core_update"

# How often the full inventory is posted. The contract asks for 15-60 minutes:
# component versions change rarely and the fleet's attribution window is two
# hours wide, so riding the 60 s metrics poll would cost bandwidth without
# improving the signal. Applying an update reports immediately regardless --
# that is what starts the observation window.
COMPONENT_REPORT_INTERVAL = 1800

# Client-side truncation cap. The server validates at 2000 per request and
# retains 800 per report, dropping the tail. Truncating here instead means a
# very large installation loses rows we chose to lose, in a documented order,
# rather than whatever happened to be last in the payload.
COMPONENT_REPORT_CAP = 750

# Field lengths the server enforces. Values are trimmed here so an over-long
# name cannot cost the whole report a 422.
COMPONENT_SLUG_MAX = 191
COMPONENT_NAME_MAX = 255
COMPONENT_VERSION_MAX = 64

# Supervisor add-on states that mean the add-on is genuinely broken. `stopped`
# is deliberately absent: stopping an add-on is something people do on purpose,
# and reporting it as a fault would attribute a deliberate act to an upgrade.
COMPONENT_ADDON_FAILED_STATES = frozenset({"error"})

# --- Consent-gated remote access -------------------------------------------
# Full design: docs/technical/remote-access.md

# The two decisions the server accepts. Sent verbatim -- the server validates
# `in:grant,deny` and anything else is a 422.
ACCESS_DECISION_GRANT = "grant"
ACCESS_DECISION_DENY = "deny"

# Scopes, as named by the server. The agent does not enforce these -- the
# controller authorises every relayed request before it is queued -- but the
# scope decides which local credential the tunnel is willing to use.
ACCESS_SCOPE_DIAGNOSTIC = "diagnostic"
ACCESS_SCOPE_MAINTENANCE = "maintenance"
ACCESS_SCOPE_FULL = "full"
# The customer's own frontend, rendered on the Dispatch side in a headless
# browser. Served with the admin credential, like full: a signed-in frontend
# can do anything an admin on this screen could.
ACCESS_SCOPE_SCREEN = "screen"

# Scopes that can be served with a read-only Home Assistant credential.
ACCESS_READ_ONLY_SCOPES = frozenset({ACCESS_SCOPE_DIAGNOSTIC})

# Consent-only scopes. Each is a standing yes that stays on until the
# homeowner turns it off -- not a timed session -- so the prompt never quotes a
# duration for one, and a grant is never recorded as a live tunnel session:
# the server has no relay rules for these, so the tunnel has nothing to serve
# under them and must not hold a credential for them.
ACCESS_SCOPE_ENHANCED_PERMISSIONS = "enhanced_permissions"
ACCESS_SCOPE_REMOTE_UI = "remote_ui"
ACCESS_STANDING_SCOPES = frozenset(
    {ACCESS_SCOPE_ENHANCED_PERMISSIONS, ACCESS_SCOPE_REMOTE_UI}
)

# Persistent notification and repairs issue ids. Both are derived from the
# session id so a request can be cleared without keeping a lookup table.
ACCESS_NOTIFICATION_PREFIX = "dispatch_access_"
ACCESS_ACTIVE_NOTIFICATION_PREFIX = "dispatch_access_active_"
ACCESS_REQUEST_ISSUE_PREFIX = "access_request_"
ACCESS_ACTIVE_ISSUE_PREFIX = "access_active_"

# Shown when the server does not name the requester.
ACCESS_UNKNOWN_REQUESTER = "A Dispatch technician"

# Long-poll ceiling. The server holds /access/poll for up to 25 s, so this only
# fires when something between here and there has stalled.
ACCESS_POLL_TIMEOUT = 40

# Back-off after a failed poll, so a server outage does not become a hot loop.
ACCESS_POLL_BACKOFF = 10

# How long a single relayed request may take locally. The server abandons an
# exchange after about 30 s, so finishing inside that leaves room to post the
# response back and still be the answer the technician sees.
ACCESS_EXECUTE_TIMEOUT = 20

# Responses cross as a database row on the server. Anything larger than this is
# refused locally rather than posted.
ACCESS_MAX_RESPONSE_BYTES = 2 * 1024 * 1024

# Local policy, applied on top of the scope the server already enforced. Only
# Home Assistant's REST API is relayed: that keeps the frontend, the auth
# endpoints (/auth/token) and anything else served by this process out of reach
# no matter what the server queues.
ACCESS_ALLOWED_PATH_PREFIX = "/api/"

# Endpoints that cannot work over a request/response relay, and would hold the
# exchange open until it timed out.
ACCESS_DENIED_PATH_PREFIXES = ("/api/stream", "/api/websocket")

# A screen session relays the frontend itself, so its local policy is a
# different shape: any read except the login and the raw socket (which only
# ever crosses as frames, through the bridge in screen.py), and writes only to
# the REST API. The same lines the server draws, drawn again here so a
# compromised server still cannot reach /auth through this house.
ACCESS_SCREEN_DENIED_PATH_PREFIXES = ("/auth", "/api/websocket")
ACCESS_SCREEN_READ_METHODS = frozenset({"GET", "HEAD"})

# Frontend bundles are larger than any REST answer. Still bounded by the
# server's 20 MB request ceiling once wrapped in JSON and base64.
ACCESS_SCREEN_MAX_RESPONSE_BYTES = 12 * 1024 * 1024

# How long frames from Home Assistant are gathered before being posted as one
# batch. Long enough to coalesce a state burst, short enough not to be seen.
ACCESS_SCREEN_FRAME_FLUSH = 0.03

# Integrations whose devices are screens someone looks at Home Assistant on.
SCREEN_DEVICE_SOURCES = ("mobile_app", "fully_kiosk")

# Re-send the device report at least this often even if nothing changed, so
# a server that lost it (a restore, a migration) gets it back.
SCREEN_DEVICES_RESEND_SECONDS = 6 * 3600

# The fastest the server may ask us to check for new sessions. Anything
# lower is ignored, so a misconfigured server cannot turn the consent poll
# into a hot loop on somebody's Home Assistant.
ACCESS_FAST_POLL_FLOOR_SECONDS = 5

# Loopback address used when Home Assistant's own internal URL is unset or
# unusable from inside this process.
ACCESS_LOCAL_FALLBACK_URL = "http://127.0.0.1:8123"

# Home Assistant system users minted for relayed requests, one per privilege
# level. Created lazily: an installation that only ever grants diagnostic
# access never gets an admin-capable credential at all.
ACCESS_SYSTEM_USER_READ_ONLY = "HA Dispatch Remote Access (read-only)"
ACCESS_SYSTEM_USER_ADMIN = "HA Dispatch Remote Access (admin)"

# Live sessions are persisted so a Home Assistant restart -- which is itself a
# common reason to grant maintenance access -- does not silently end the
# agent's half of a session the customer already approved.
ACCESS_STORAGE_KEY = "ha_dispatch_client.remote_access"
ACCESS_STORAGE_VERSION = 1

# --- Client self-update -----------------------------------------------------
# Full design: docs/technical/self-update.md

# Ed25519 public keys trusted to sign client releases, keyed by the key_id the
# server quotes in its release payload. Values are base64-encoded 32-byte raw
# public keys.
#
# Pinned here, in the client, on purpose. Installing a release is remote code
# execution on this machine, so the server must not be the thing that decides
# what code runs -- only whether and when an update is offered. An attacker who
# fully owns the Dispatch server can still serve nothing but releases we signed.
#
# EMPTY BY DEFAULT, AND THAT IS DELIBERATE: with no keys pinned, every install
# fails verification and self-update is inert. Shipping a placeholder key that
# nobody controls would be far worse than shipping none. Populate this from
# scripts/generate_signing_key.py before enabling updates.
RELEASE_SIGNING_KEYS: dict[str, str] = {
    "hadc-2026-01": "U5xJWwPubWX4fWLLvcCjxV4GmjC8GEkCGPDBzg99hfI=",
}

# Hosts a release archive may be downloaded from. The signature is the real
# control -- a tampered archive fails verification wherever it came from -- so
# this is defence in depth, and keeps a server-supplied URL from being used to
# probe arbitrary hosts from inside the user's network.
RELEASE_ALLOWED_HOSTS = frozenset({
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
})

# Per-request aiohttp header limits for the release download (default 8190).
# github.com's redirect for a release asset carries a >9 KB CSP header.
RELEASE_MAX_HEADER_BYTES = 16384

# desired_state keys controlling updates, pushed from the server.
CONF_UPDATE_CHANNEL = "update_channel"
CONF_AUTO_UPDATE = "auto_update"
CONF_TARGET_VERSION = "target_version"
CONF_UPDATE_WINDOW = "update_window"
CONF_RESTART_AFTER_UPDATE = "restart_after_update"

DEFAULT_UPDATE_CHANNEL = "stable"
DEFAULT_AUTO_UPDATE = False
DEFAULT_RESTART_AFTER_UPDATE = True

# Download and extraction caps. The archive is a handful of Python files; these
# are generous by an order of magnitude and exist to bound the damage from a
# hostile or corrupt payload rather than to be tuned.
UPDATE_MAX_ARCHIVE_BYTES = 25 * 1024 * 1024
UPDATE_MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
# Refuse to start if free disk space is under this multiple of the archive size.
UPDATE_DISK_HEADROOM_FACTOR = 5

# Working tree, relative to the Home Assistant config directory. Deliberately
# NOT under custom_components/: Home Assistant's loader treats every directory
# there containing a manifest.json as an integration, so a backup copy parked
# there would be a second integration claiming this domain.
UPDATE_WORK_DIR = ".ha_dispatch_client"
# Where HACS keeps its live state (hass.data[HACS_DOMAIN]), the domain of the
# Marketplace that replaces it from Home Assistant 2026.11, and the repository
# either knows this integration as. Used to keep the store's record of the
# installed version honest after a self-update -- see
# ClientUpdater.async_sync_hacs -- and to list its repositories in the
# component inventory. A fork that renames the repository still gets found, by
# domain, among the store's installed repositories.
HACS_DOMAIN = "hacs"
HACS_REPOSITORY_FULL_NAME = "straplocked/ha-client"
HACS_REPOSITORY_SIGNAL = "hacs_dispatch_repository"
MARKETPLACE_DOMAIN = "marketplace"
MARKETPLACE_REPOSITORY_SIGNAL = "marketplace_repository"
UPDATE_BACKUP_SUBDIR = "backups"
UPDATE_STAGING_SUBDIR = "staging"
UPDATE_BACKUP_KEEP = 2

# Pending-update record. Stored via Home Assistant's storage helper, in
# config/.storage/ -- it has to outlive the swap that replaces this very
# directory, so it cannot live alongside the code it describes.
UPDATE_STORAGE_KEY = "ha_dispatch_client.update"
UPDATE_STORAGE_VERSION = 1

# Release payload keys, as sent by the server on the status response.
RELEASE_KEY = "client_release"
# On the release object: true when Dispatch wants this release installed now --
# a technician pushed it to this house, or the house holds a binding
# enhanced-permissions grant. Installs exactly as auto_update would, window,
# pin and signature checks included. Absent (an older server) means false.
RELEASE_INSTALL_KEY = "install"

# --- Consent-gated remote updates -------------------------------------------
# Full design: docs/technical/remote-updates.md
#
# Distinct from client self-update above: this updates Home Assistant *itself*
# -- Core, OS and add-ons -- on the homeowner's consent, whereas self-update
# replaces this integration's own code. Both report phase by phase, and both
# report before touching anything so a restart that never comes back is still a
# signal.

# Component kinds the server will ask us to update. A subset of the inventory
# kinds -- integrations and HACS are not updated through this path.
UPDATE_RUN_KIND_CORE = COMPONENT_KIND_CORE
UPDATE_RUN_KIND_OS = COMPONENT_KIND_OS
UPDATE_RUN_KIND_SUPERVISOR = COMPONENT_KIND_SUPERVISOR
UPDATE_RUN_KIND_ADDON = COMPONENT_KIND_ADDON

# Report statuses, as validated by the server (InstallationUpdateEvent).
UPDATE_RUN_STATUS_STARTED = "started"
UPDATE_RUN_STATUS_PROGRESS = "progress"
UPDATE_RUN_STATUS_SUCCESS = "success"
UPDATE_RUN_STATUS_FAILED = "failed"

# Phases, in the order they run. A failure from `apply` onward means the
# installation has already been changed and may need the pre-update backup.
UPDATE_RUN_PHASE_BACKUP = "backup"
UPDATE_RUN_PHASE_DOWNLOAD = "download"
UPDATE_RUN_PHASE_APPLY = "apply"
UPDATE_RUN_PHASE_RESTART = "restart"
UPDATE_RUN_PHASE_CONFIRM = "confirm"

# The update entities the Supervisor exposes for the platform itself. An add-on
# has one too, but its id is derived from a name the user can edit, so it is
# resolved at run time from the Supervisor slug in its icon URL instead.
#
# Everything is installed through `update.install`: the Supervisor's own
# `hassio.addon_update` was deprecated in Home Assistant 2024.11 in favour of
# the update entity, and calling it on a recent core fails.
UPDATE_ENTITY_CORE = "update.home_assistant_core_update"
UPDATE_ENTITY_OS = "update.home_assistant_operating_system_update"
UPDATE_ENTITY_SUPERVISOR = "update.home_assistant_supervisor_update"

# Prefix for the name given to a pre-update backup, so it is recognisable in the
# Supervisor's backup list and on the audit receipt.
UPDATE_RUN_BACKUP_PREFIX = "HA Dispatch pre-update"

# A run's target component, persisted across the restart a Core or OS update
# causes -- the confirmation that the new version actually took has to survive
# the very restart it is confirming, so it cannot live in memory.
UPDATE_RUN_STORAGE_KEY = "ha_dispatch_client.update_run"
UPDATE_RUN_STORAGE_VERSION = 1

# How long a single relayed update phase may take against the Supervisor. A full
# backup of a large system is slow, so this is generous.
UPDATE_RUN_OPERATION_TIMEOUT = 1800

# How long the boot-time confirmation waits for Home Assistant to know what is
# installed. Right after a reboot the Supervisor integration and its update
# entities load at their own pace; a version read before then is no answer, so
# the confirmation retries rather than declaring failure off a source that has
# not loaded yet. 20 x 15 s: five minutes.
UPDATE_RUN_CONFIRM_ATTEMPTS = 20
UPDATE_RUN_CONFIRM_INTERVAL = 15

# --- Backup reporting -------------------------------------------------------
# Full design: docs/technical/backup-reporting.md

# How often Home Assistant's backup list is checked for backups the server has
# not heard about. The server's freshness alerts start at 30 hours, so half an
# hour of lag is invisible; a backup finishing is also noticed as it happens
# and reported on the next tick.
BACKUP_SCAN_INTERVAL = 1800

# Backup slugs. The server scores freshness and size per slug, so a slug must
# name one schedule whose backups are comparable with each other.
BACKUP_SLUG_AUTOMATIC = "automatic"
BACKUP_SLUG_MANUAL = "manual"

# Wire values for `type`. The server rejects anything else with a 422.
BACKUP_TYPE_FULL = "full"
BACKUP_TYPE_PARTIAL = "partial"

# The first scan after install (or after re-enrolment) reports at most this many
# existing backups per slug -- enough history for the server's size check, which
# compares against the median of the last 5 -- rather than years of them.
BACKUP_BACKFILL_PER_SLUG = 10

# The server accepts at most 100 backups per batch request.
BACKUP_BATCH_MAX = 100

# Agents whose archive is checksummed. backup.local is read from disk. Every
# Supervisor agent is streamed through the Supervisor: hassio.local is this
# machine's /backup, and hassio.<mount> is a network share on the house's own
# LAN. Cloud and other off-site agents are never hashed, because that would
# mean downloading the whole archive over the internet.
BACKUP_AGENT_CORE_LOCAL = "backup.local"
BACKUP_AGENT_SUPERVISOR_LOCAL = "hassio.local"
BACKUP_AGENT_SUPERVISOR_PREFIX = "hassio."

# Backup ids already reported, per installation, so a restart neither resends
# history nor re-hashes archives.
BACKUP_STORAGE_KEY = "ha_dispatch_client.backups_reported"
BACKUP_STORAGE_VERSION = 1

# --- Floorplan deploy --------------------------------------------------------
# A technician uploads a floor-plan sketch to HA Dispatch; a render pipeline
# there (not this agent's concern) turns it into a GLB 3D model, backplate
# renders, a room hotspot map, and a device-to-room placement map. This
# agent's job is narrow: notice a pending deploy, pull the plan assets down,
# and turn them into a "Home 3D" Lovelace dashboard. Modelled on the remote
# updates polling shape (updates.py), not tunnel.py's live relay -- a deploy
# is a multi-step background job, not a request Dispatch is waiting on
# synchronously.

FLOORPLAN_REPORT_STATUS_DONE = "done"
FLOORPLAN_REPORT_STATUS_FAILED = "failed"

# Where the downloaded assets land, relative to the Home Assistant config
# directory. Under www/ on purpose -- that is the one config subdirectory
# Home Assistant serves back out over HTTP, at /local/..., which is what the
# Lovelace card's image URLs reference.
FLOORPLAN_ASSET_DIR = ("www", "ha_dispatch", "floorplan")
FLOORPLAN_LOCAL_URL_PREFIX = "/local/ha_dispatch/floorplan"

# The legacy hero render. Only ever used now as a floor's image of last
# resort for a deploy job from before per-floor plan renders; the GLB model
# that used to sit beside it is no longer downloaded at all.
FLOORPLAN_BACKPLATE_NAME = "backplate.png"
FLOORPLAN_HOTSPOTS_NAME = "hotspots.json"
FLOORPLAN_HA_MAP_NAME = "ha_map.json"
# The exact feet->pixel affine transform for each level's top-down plan
# backplate (see pauls-house-3d/pipeline/build.py's render_dashboard_plans).
# Optional: an older deploy job predating this may not carry one, in which
# case the dashboard falls back to the old bounding-box approximation.
FLOORPLAN_PLAN_TRANSFORM_NAME = "plan_transform.json"
# Local filename for one level's top-down plan render, keyed the same as
# hotspots.json / plan_transform.json (e.g. "plan_Floor_1.png").
FLOORPLAN_PLAN_BACKPLATE_NAME_FMT = "plan_{level_key}.png"

# The same plan rendered for one of the other display rotations. The 0 case
# deliberately keeps the unsuffixed name above, so a plan deployed before
# per-rotation backplates existed still loads, and an older agent still finds
# the image it expects.
#
# Why four images instead of rotating one: the card turns the whole plan with
# a single transform, which turns the baked shadow with it and reads as the
# sun having moved. It cannot be fixed by rendering once, because a house has
# one tablet per FLOOR and each sets its own rotation -- the same plan is on a
# panel at 0 and a panel at 270 at the same moment, and only a different image
# per rotation can be right for both.
FLOORPLAN_PLAN_BACKPLATE_ROTATED_NAME_FMT = "plan_{level_key}_{degrees}.png"

# Per-floor view rotation, read out of that level's own plan_transform.json
# entry (beside "name" and "elev"). THE CROSS-REPO CONTRACT, decided before
# this batch and not ours to rename: ha-dispatch writes the key at import,
# ha-client reads it as the DEFAULT, and a per-panel override set by hand at
# the tablet wins over it.
#
# An integer, one of 0/90/180/270, clockwise, applied at DISPLAY time -- the
# plan render itself is never re-rendered and the coordinates in the card
# config are never pre-rotated, because the backplate is a PNG this client
# cannot rotate: baking the polygons while the image stayed put is exactly
# how the shapes come unregistered from the picture underneath. Anything
# else -- absent, a string, 45, null, 450, True -- means 0, so every plan
# deployed before ha-dispatch grew this field keeps rendering as it did.
FLOORPLAN_ROTATION_KEY = "plan_rotation_deg"

# Below this many square feet, a room with no controls of its own is drawn
# without a name chip -- it stays tappable, it just stops shouting.
#
# Paul Scott's house is why this exists: 20 rooms on its first floor, and the
# chips collided into an unreadable pile through the middle, where the plan is
# all closets, stairs and entries. Every one of those said "no devices", so
# the clutter was bought with nothing.
#
# 50 is a judgement, not a measurement, and it is the number most worth
# revisiting with a second house: it keeps the Garage Entry (64.8 SF) and
# drops the Half Bathroom (39.5). Raising it quietens the plan further at the
# cost of hiding rooms a homeowner would recognise. A room WITH controls is
# never hidden by this, however small -- its label is how you find the
# controls.
FLOORPLAN_LABEL_MIN_SF = 50.0
FLOORPLAN_ROTATIONS: tuple[int, ...] = (0, 90, 180, 270)

# Cap on a single asset download. Generous for a high-resolution plan
# render (the GLB this was originally sized for is no longer fetched); exists
# to bound the damage from a misbehaving or compromised server rather than
# to be tuned, same spirit as the self-update archive caps in updater.py.
FLOORPLAN_MAX_ASSET_BYTES = 50 * 1024 * 1024
FLOORPLAN_DOWNLOAD_CHUNK_BYTES = 65536

# The storage-mode dashboard this agent creates or updates. Written directly
# via homeassistant.helpers.storage.Store -- the same helper this integration
# already uses for its own state -- rather than through hass.data["lovelace"]'s
# live collections, whose shape cannot be verified without a real, installed
# Home Assistant core. See floorplan.py for the reasoning.
FLOORPLAN_DASHBOARD_URL_PATH = "home-3d"
FLOORPLAN_DASHBOARD_TITLE = "Home 3D"
FLOORPLAN_DASHBOARD_ICON = "mdi:home-modern"
FLOORPLAN_DASHBOARDS_STORAGE_KEY = "lovelace_dashboards"
# Must match FLOORPLAN_DASHBOARD_URL_PATH exactly: Home Assistant's own
# lovelace/dashboard.py formats this as CONFIG_STORAGE_KEY.format(item["id"]),
# and the dashboard's "id" *is* its url_path ("home-3d", hyphen) -- writing
# "lovelace.home_3d" (underscore) here left the dashboard registered with no
# card config Home Assistant could ever find, confirmed against a real
# throwaway core (the panel never registered at all, presumably because the
# registry item this key is namespaced under never resolved consistently).
FLOORPLAN_DASHBOARD_STORAGE_KEY = f"lovelace.{FLOORPLAN_DASHBOARD_URL_PATH}"
FLOORPLAN_STORAGE_VERSION = 1

# The installer's own corrections to where a device sits, persisted in this
# integration's own Store (not Lovelace's). The render pipeline's automatic
# placement is, in the customer's words, "weak at BEST" until a definitive
# inventory exists per project, so an installer standing in the house is the
# best source of truth available -- and a correction is worthless if the next
# redeploy, which rebuilds the whole dashboard from freshly downloaded
# manifests, throws it away. Keyed by ha_map.json's own device slug (e.g.
# `thermostat.great_room.01`), which is stable across a redeploy; never by the
# bound Home Assistant entity id, which is exactly what a correction changes,
# nor by a position in the manifest's device list, which reorders freely.
# Each value is {"room", "floor_key", "bound_entity"} -- a room name as
# hotspots.json spells it, the level key it belongs to, and a real HA entity
# id to pin (or None to leave the matcher's own conclusion in place).
FLOORPLAN_OVERRIDES_STORAGE_KEY = "ha_dispatch_client.floorplan_overrides"
FLOORPLAN_OVERRIDES_STORAGE_VERSION = 1

# Where a stored correction came from. `local` is one made in this house
# through assign_floorplan_device; `dispatch` is one a technician made on
# Dispatch and the server sent with a deploy, in the pending payload's
# `corrections` map (same shape, keyed by the same device slug). The server's
# map is authoritative for its own entries: each deploy that carries it
# replaces every dispatch-origin entry wholesale, and outranks a local entry
# for the same slug. A local entry for any other slug is never touched by it.
# A stored entry with no recorded origin predates the distinction and is
# local. Kept beside the corrections in the same store document
# ({"overrides": {...}, "origins": {slug: origin}}) so the correction shape
# itself is unchanged.
FLOORPLAN_CORRECTIONS_KEY = "corrections"
FLOORPLAN_OVERRIDE_ORIGIN_LOCAL = "local"
FLOORPLAN_OVERRIDE_ORIGIN_DISPATCH = "dispatch"

# Why an installer's correction was thrown away at redeploy time. Dropped
# rather than kept: a manifest that no longer lists the device, or a plan
# that no longer has the room, has moved on, and an override nobody can see
# and nothing can apply is how this becomes unmaintainable. Both are reported
# with the deploy so Dispatch can tell the installer their correction is gone.
FLOORPLAN_OVERRIDE_DROP_NO_DEVICE = "unknown_device"
FLOORPLAN_OVERRIDE_DROP_NO_ROOM = "unknown_room"

# Reasons a device record carries when a human, not the matcher, decided
# where it goes. Distinct from the matcher's own reasons ("room_word",
# "only_entity", ...) on purpose: the deploy report has to be able to say
# which conclusions were automatic and which were corrected, and each
# overridden record also carries what the matcher had concluded instead.
FLOORPLAN_REASON_OVERRIDE_ENTITY = "override_entity"
FLOORPLAN_REASON_OVERRIDE_ROOM = "override_room"
FLOORPLAN_REASON_OVERRIDE_DROPPED = "override_dropped"

# A device the estimate never listed -- a showroom TV, a Hue lamp -- that a
# technician dragged into a room from the house's own device list. It rides
# the existing corrections map under a reserved slug, "added:<entity id>",
# with that entity pinned, so it gets the corrections' room lookup, their
# survival across a redeploy and their "dropped" reporting for free. ha_map
# slugs are dotted and never carry a colon, so the prefix cannot collide.
# Its record's `via` is FLOORPLAN_VIA_ADDED, so the report can tell an added
# device from a corrected estimate line.
FLOORPLAN_ADDED_SLUG_PREFIX = "added:"
FLOORPLAN_VIA_ADDED = "added"

# The device list (catalog.py). Only what a room panel can show or drive;
# sensors only of the kinds a room reads out. Sent when it changes and at
# least every FLOORPLAN_CATALOG_REFRESH_SECONDS, never every 60 s poll.
FLOORPLAN_CATALOG_DOMAINS: tuple[str, ...] = (
    "light", "switch", "fan", "cover", "lock", "climate", "water_heater",
    "media_player", "remote", "scene", "script", "input_boolean", "humidifier",
    "siren", "alarm_control_panel", "camera", "vacuum", "valve",
)
FLOORPLAN_CATALOG_SENSOR_CLASSES: dict[str, tuple[str, ...]] = {
    "sensor": ("temperature", "humidity", "illuminance", "carbon_dioxide", "pm25"),
    "binary_sensor": ("motion", "occupancy", "presence", "door", "window", "opening"),
}
FLOORPLAN_CATALOG_LIMIT = 2000
FLOORPLAN_CATALOG_REFRESH_SECONDS = 6 * 60 * 60

# The room-first Lovelace card, which is the primary UI metaphor of the whole
# product: a floor's plan is drawn as tappable rooms, and tapping one opens a
# modal holding that room's own inventory controls. There are no loose device
# icons scattered over the plan any more -- a homeowner taps the kitchen, not
# a 24px glyph that may or may not be the dishwasher.
#
# It has to be a custom card: no stock Lovelace card can draw a room polygon
# as a hit target, let alone grey the rest of the floor out around the room in
# focus. It is hand-written, dependency-free ES -- no node, no bundler, no
# TypeScript, no build step -- because this repository has no JavaScript
# toolchain and must stay installable by HACS exactly as it sits.
FLOORPLAN_CARD_ELEMENT = "ayvra-room-plan"
FLOORPLAN_CARD_TYPE = f"custom:{FLOORPLAN_CARD_ELEMENT}"
FLOORPLAN_CARD_FILENAME = f"{FLOORPLAN_CARD_ELEMENT}.js"
# Where the card ships inside the integration, relative to this package. The
# deploy copies it from here into FLOORPLAN_ASSET_DIR, because /local/ (i.e.
# config/www/) is the only directory Home Assistant serves back out over HTTP
# without a bespoke static-path registration.
FLOORPLAN_CARD_SOURCE_DIR = "www"

# The Lovelace resource row that makes the browser load the card at all.
# Registered as a "module" (an ES module, which is what the card is) and --
# critically -- with a version query string: Home Assistant caches frontend
# resources hard, exactly as it caches manifest.json and strings.json, so a
# redeploy that reuses the bare URL serves the browser's old copy of the card
# forever. The query string changes with the installed client version, which
# is the only thing that changes when the card's code does. Matching ignores
# the query string so a version bump updates the one row instead of leaving a
# second, stale resource behind.
FLOORPLAN_RESOURCE_TYPE = "module"
# Filing a deployed plan's devices into the house's own Home Assistant areas
# (areas.py). Asked for per deploy, by the pending payload's `area_sync`:
# absent means leave the area registry alone, which is the default and what
# every deploy before this did. `fill` files only entities with no area at
# all; `move` also refiles an entity the homeowner has in another area. The
# server queues a deploy only under enhanced permissions, and this client
# checks its own record of that grant too before writing the registry.
FLOORPLAN_AREA_SYNC_KEY = "area_sync"
AREA_SYNC_FILL = "fill"
AREA_SYNC_MOVE = "move"
AREA_SYNC_MODES = (AREA_SYNC_FILL, AREA_SYNC_MOVE)
AREA_SYNC_DONE = "done"
AREA_SYNC_REFUSED = "refused"
AREA_SYNC_FAILED = "failed"
# Why an entity was left where it was.
AREA_SYNC_SKIP_NOT_REGISTERED = "not_registered"
AREA_SYNC_SKIP_FILED_ELSEWHERE = "filed_elsewhere"
AREA_SYNC_SKIP_TWO_ROOMS = "two_rooms"
AREA_SYNC_REFUSED_NO_GRANT = "no_grant"
# How many filed/skipped rows one report carries; the counts are always whole.
AREA_SYNC_REPORT_LIMIT = 200

FLOORPLAN_RESOURCES_STORAGE_KEY = "lovelace_resources"
FLOORPLAN_RESOURCE_ID = f"{DOMAIN}_room_plan_card"

# A device whose room is not on the floor being drawn. Under the room
# metaphor a device is placed by its room, not by its coordinates: the plan
# has no loose icons to anchor, so a device with no xy_ft is perfectly
# placeable and a device whose room no longer exists on the plan is not.
FLOORPLAN_REASON_NO_ROOM_ON_PLAN = "no_room_on_plan"

FLOORPLAN_NOTIFICATION_ID = f"{DOMAIN}_floorplan"

# ha_map.json's `cls` -- the render pipeline's own device class, invented from
# the estimate line item -- mapped to the Home Assistant `device_class` a
# candidate entity must itself declare before it may be bound to that device.
# Only classes whose whole point is the *reading* are listed: a "heat/ac
# register" is placed in the `sensor` domain as a room temperature readout, so
# binding it to a humidity or power sensor that happens to share a room word
# puts a confidently wrong number on the homeowner's plan. A cls absent from
# this map is matched on domain alone, exactly as before -- in particular a
# `thermostat` is a `climate` entity, which carries no device_class at all.
FLOORPLAN_DEVICE_CLASS_BY_CLS: dict[str, str] = {
    "vent": "temperature",
    "temperature": "temperature",
}

# A reading taken outdoors is not an indoor room's reading. The first fleet of
# Home 3D plans showed outdoor temperatures as every room's indoor
# temperature, because the only temperature sensor in those houses was the
# weather integration's. An entity in one of these domains, or carrying one of
# these words in its entity id, its friendly name or the Area it is filed
# under, can never satisfy a per-room reading. Word tokens, not substrings, so
# "ambient" does not catch "Ambient-Lite Lamp"'s room; "outdoors" is listed
# alongside "outdoor" because the tokeniser does not stem.
FLOORPLAN_OUTDOOR_DOMAINS: frozenset[str] = frozenset({"weather"})
FLOORPLAN_OUTDOOR_TOKENS: frozenset[str] = frozenset(
    {
        "outdoor",
        "outdoors",
        "outside",
        "exterior",
        "ambient",
        "roof",
        "yard",
        "garden",
        "patio",
        "deck",
        "balcony",
    }
)

# Entity keys
BINARY_SENSOR_PENDING_CONSENT = "pending_consent"
SENSOR_STATUS = "status"
SENSOR_CONFIG_VERSION = "config_version"
SENSOR_CPU_LOAD = "cpu_load"
SENSOR_MEMORY_USED = "memory_used"
SENSOR_DISK_FREE = "disk_free"

# Attribute keys
ATTR_INSTALLATION_ID = "installation_id"
ATTR_LAST_SEEN = "last_seen_at"
ATTR_HA_VERSION = "ha_version"
ATTR_CONFIG_VERSION = "config_version"
ATTR_POLL_INTERVAL = "poll_interval_seconds"


# Remote UI: the homeowner's own way in, through the Dispatch relay
# (docs/technical/remote-access.md, "Remote UI"). Slice 1 is configured by
# files placed in this directory under the HA config dir; no directory means
# the feature is off and nothing is attempted -- fail closed, like the tunnel.
REMOTE_UI_DIR = ("ha_dispatch_client", "remote_ui")
REMOTE_UI_CONFIG_FILE = "remote_ui.json"
REMOTE_UI_CERT_FILE = "fullchain.pem"
REMOTE_UI_KEY_FILE = "privkey.pem"
REMOTE_UI_DEFAULT_PORT = 443
# Must match what the relay's minter writes into the token.
REMOTE_UI_DEFAULT_PROTOCOL_VERSION = 2
# A dial that has not completed in this long is given up and retried.
REMOTE_UI_CONNECT_TIMEOUT = 30
# After a drop, wait a random spell in this range before redialling, so a
# relay restart is followed by a trickle of reconnects rather than a storm.
REMOTE_UI_RECONNECT_MIN = 1.0
REMOTE_UI_RECONNECT_MAX = 15.0
# The provisioner (slice 2) asks Dispatch for the desired state on the
# coordinator's cadence and acts only when config_version moves, so the
# common "nothing changed" poll costs one GET and writes nothing.
REMOTE_UI_POLL_SECONDS = 60
# The relay token lives 30 days; re-mint it when this little of it is left.
REMOTE_UI_TOKEN_REFRESH_SECONDS = 48 * 3600
# The certificate lives five years; ask for a new one when this few days remain.
REMOTE_UI_CERT_RENEW_DAYS = 60
# A provisioning step the server refused (409/422/429) or that failed on the
# wire is not retried every minute: wait this long before asking again.
REMOTE_UI_RETRY_SECONDS = 300
# Private key and config carry secrets; the certificate is public.
REMOTE_UI_SECRET_FILE_MODE = 0o600

# Remote UI sits behind a proxy the house does not control, so Home Assistant
# must be told which peers may set X-Forwarded-For. The list is written to
# http.yaml, beside (not inside) the remote_ui/ secrets directory, and pulled
# into configuration.yaml by one include line -- only when there is no http:
# key already. See http_config.py.
REMOTE_UI_HTTP_FILE = ("ha_dispatch_client", "http.yaml")
REMOTE_UI_HTTP_INCLUDE = "http: !include ha_dispatch_client/http.yaml"
REMOTE_UI_HTTP_COMMENT = (
    "# Managed by HA Dispatch Client (remote access): trusted proxies for the relay."
)
# The house tells Dispatch how it is doing on change and at least this often.
REMOTE_UI_STATUS_INTERVAL_SECONDS = 600
# The server validates last_error at this many characters and answers 422
# to anything longer, which would silence every status report from a house
# whose dial error happens to be verbose. Cut it here, not there.
REMOTE_UI_STATUS_ERROR_MAX_CHARS = 500

# The provisioner stamps the config file it writes, so "off" from the server
# removes only files this client wrote and never a hand-placed set.
REMOTE_UI_MANAGED_KEY = "managed_by"
REMOTE_UI_MANAGED_VALUE = "dispatch"

# The homeowner is told, in their own Home Assistant, when their home becomes
# reachable: one persistent notification under this id, updated in place when
# the address changes and dismissed when the server says off. Raised only
# when the desired state carries an ``announce`` block -- hand-placed files
# announce nothing. There is deliberately no Repairs issue: the notification
# is the surface and the consent page is the switch.
REMOTE_UI_NOTIFICATION_ID = "remote_ui_on"
# ``announce.consent_method`` when the installer's Offer was covered by the
# homeowner's standing enhanced-permissions grant (no separate tap).
REMOTE_UI_CONSENT_ENHANCED = "enhanced"
# The port left out of the address the homeowner types.
REMOTE_UI_PUBLIC_PORT = 443

# --- Enhanced permissions ("Hands-off remote configuration") ---------------
# Full design: docs/technical/remote-access.md, "Enhanced permissions".

# How the server says a grant was given. Only an admin-attested grant -- an
# installer ticking the box, not the homeowner saying yes -- raises a
# notification here: the homeowner did not do it, so they are told it is on,
# by whom, and how to turn it off.
ENHANCED_METHOD_ADMIN_ATTESTED = "admin_attested"

# One notification, replaced rather than stacked.
ENHANCED_NOTIFICATION_ID = "enhanced_permissions_on"

# The last grant_id announced, so a restart does not tell the homeowner twice.
ENHANCED_STORAGE_KEY = "ha_dispatch_client.enhanced_permissions"
ENHANCED_STORAGE_VERSION = 1

# --- Discovered devices (discovery.py) --------------------------------------
# Full design: docs/technical/discovery-report.md.

# The flow sources that mean "Home Assistant found this by itself". A flow a
# person started (user, reauth, reconfigure, import, ...) is never reported.
DISCOVERY_SOURCES: frozenset = frozenset({
    "zeroconf", "ssdp", "dhcp", "homekit", "bluetooth", "usb", "mqtt",
    "hassio", "integration_discovery", "discovery",
})
# A config entry someone pressed Ignore on; reported with ignored: true.
DISCOVERY_SOURCE_IGNORE = "ignore"
# Cap on one report; beyond it the report says truncated: true.
DISCOVERY_LIMIT = 200
# Sent when the list changes, and at least this often even when it does not.
DISCOVERY_REFRESH_SECONDS = 6 * 60 * 60
# The server's column widths (key <= 191, name/host <= 255, domain <= 64).
DISCOVERY_KEY_MAX = 191
DISCOVERY_TEXT_MAX = 255
DISCOVERY_DOMAIN_MAX = 64

# --- Managed automations (automations.py) -----------------------------------
# Full design: docs/technical/managed-automations.md.
#
# The local refusal policy. Server content is data, never code: anything
# outside these allowlists rejects the one automation it is in, and a
# template anywhere (HA's own markers: {{, {%, {#) rejects it too.

# Every automation this client writes, and the only ones it ever touches.
AUTOMATION_ID_PREFIX = "ha_dispatch_"
AUTOMATION_ID_PATTERN = r"^ha_dispatch_[0-9]+$"
AUTOMATION_TRIGGERS: frozenset = frozenset({"time", "sun", "state", "homeassistant"})
# "trigger" is beyond the contract's list on purpose: the "Open and close"
# and "Lights at sunset" templates are one automation with two triggers and a
# choose between them, and a trigger-id condition is the only way to tell
# which fired. It matches a trigger id against a literal -- data, not code.
AUTOMATION_CONDITIONS: frozenset = frozenset(
    {"time", "sun", "state", "and", "or", "not", "trigger"}
)
AUTOMATION_ACTION_DOMAINS: frozenset = frozenset({"light", "switch", "media_player", "scene"})
AUTOMATION_MODES: frozenset = frozenset({"single", "restart", "queued", "parallel"})
AUTOMATION_TEMPLATE_MARKERS: tuple = ("{{", "{%", "{#")

# The file Home Assistant's own automation editor writes, and the one line in
# configuration.yaml that has to load it.
AUTOMATIONS_FILENAME = "automations.yaml"

# Status states and reasons (POST .../automations/status).
AUTOMATION_STATE_APPLIED = "applied"
AUTOMATION_STATE_REFUSED = "refused"
AUTOMATION_STATE_FAILED = "failed"
AUTOMATION_STATE_UNSUPPORTED = "unsupported"
AUTOMATION_REASON_NO_GRANT = "enhanced_permissions"
AUTOMATION_REASON_NO_INCLUDE = "no_automations_yaml"

# A status is sent when the version or state changes, and at least this often.
AUTOMATION_STATUS_REFRESH_SECONDS = 6 * 60 * 60

# The last desired version applied, so a restart does not rewrite a file the
# homeowner has since edited under the same version.
AUTOMATION_STORAGE_KEY = "ha_dispatch_client.automations"
AUTOMATION_STORAGE_VERSION = 1
