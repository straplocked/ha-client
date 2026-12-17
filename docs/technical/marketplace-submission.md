# Marketplace Catalog Submission

What it takes to get HA Dispatch Client into the Home Assistant Marketplace
catalog (the former HACS default list), what this repository already does
about it, and the steps that are **yours to do by hand**.

**Status (2026-12-16): submitted, waiting on the catalog's maintainers.**
Steps a-f of section 3 are done; step g waits on the merge.

| Step | State | Record |
|---|---|---|
| a. Repository settings | done | description, topics `home-assistant`, `hacs`, `homeassistant-integration`, `custom-component`; issues on; licence detected as `mit` |
| b. Work on `main` | done | the integration, `hacs.json` and the validation workflow are on `main` |
| c. Validation run by hand | done, green | [run 49959849200](https://github.com/straplocked/ha-client/actions/runs/49959849200) on `main`: HACS action 10/10 checks with no `ignore:` key, hassfest 0 invalid integrations |
| d. Brands | done, nothing to submit | the HACS `brands` check passed on the `brand/` folder |
| e. Full release | done | [v1.14.1](https://github.com/straplocked/ha-client/releases/tag/v1.14.1) with `ha_dispatch_client.zip`, `.zip.sha256`, `.zip.sig` |
| f. `hacs/default` pull request | open, all 14 checks green | [hacs/default#16596](https://github.com/hacs/default/pull/16596), from the fork `straplocked/default`, branch `add-straplocked-ha-client` |
| g. After it merges | waiting | a maintainer merges; this can take months. Do not request reviews |

Every outward-facing step (repository settings, a release, a pull request to
another repository) was and remains a decision for the owner. Section 3 is
kept as the procedure, for a resubmission or for another repository.

---

## 1. Research record (read 2026-11-11)

| Question | Answer | Source |
|---|---|---|
| Is there still a separate default list? | The catalog is still fed by a pull request to the `hacs/default` repository. HACS became the built-in Marketplace in Home Assistant 2026.11 | <https://www.home-assistant.io/blog/2026/11/04/release-202611/> and <https://www.hacs.xyz/docs/publish/include/> |
| What must a repository meet? | Public on GitHub, passes the HACS action with no ignores, passes hassfest, has a full GitHub **release** (not just a tag), submitted by the owner from a personal account | <https://www.hacs.xyz/docs/publish/include/> |
| Automated checks | brands, core-domain conflict, manifest, hacs-validation, `hacs.json` has a `name`, not archived, at least one release, owner, OSI licence (GitHub must detect it), description + issues enabled + topics, JSON lint and sorted-order lint on the PR | same |
| Integration layout | one integration per repository under `custom_components/<domain>/`; `README.md` and `hacs.json` in the root; manifest keys `domain`, `documentation`, `issue_tracker`, `codeowners`, `name`, `version` | <https://www.hacs.xyz/docs/publish/integration/> |
| `hacs.json` keys | `name` (required), `homeassistant` (minimum version), `zip_release` + `filename`, `content_in_root`, `country`, and others | <https://www.hacs.xyz/docs/publish/start/> |
| Brands: is a `home-assistant/brands` PR still needed? | **No.** From Home Assistant 2026.3 a custom integration ships its own images in `custom_components/<domain>/brand/` and they take priority. The HACS `brands` check accepts a `brand/` directory holding at least `icon.png` | <https://contributors.home-assistant.io/blog/2026/02/24/brands-proxy-api>, <https://contributors.home-assistant.io/core/integrations/brands/>, <https://www.hacs.xyz/docs/publish/integration/> |
| The two actions | `hacs/action` with `category: integration`; `home-assistant/actions/hassfest` | <https://www.hacs.xyz/docs/publish/action/> |
| Manifest rules (hassfest) | `domain` first, `name` second, remaining keys alphabetical; `documentation` must be https and a custom integration's own; `iot_class` required; `version` required for a custom integration; never list `persistent_notification` or `homeassistant` as dependencies | <https://contributors.home-assistant.io/core/integrations/manifest/> |

Gaps in what could be read, so check them on the day: the exact text of the
"coming from HACS" publishing section of the Marketplace documentation was
not retrievable, and the release post says little about publishing. The
`hacs/default` PR template was read verbatim on 2026-12-16 and is what
section 3f now quotes.

---

## 2. What this repository already does

| Requirement | Where |
|---|---|
| HACS action and hassfest on every PR to `main`, every push to `main`, and on demand | `.github/workflows/validate.yml`. It deliberately has **no** bare `push:` and no schedule, so batch and feature branches never spend CI minutes |
| Manifest valid, keys in hassfest order, https documentation and issue tracker, `iot_class`, `integration_type`, `version` | `custom_components/ha_dispatch_client/manifest.json`, pinned by `tests/test_marketplace_metadata.py` |
| `hacs.json` with a name and a Home Assistant floor (`2025.1.0`) | `hacs.json` |
| Brand icon inside the integration | `custom_components/ha_dispatch_client/brand/icon.png` (256 px) and `icon@2x.png` (512 px) |
| Runtime translations | `custom_components/ha_dispatch_client/translations/en.json`, held byte-for-byte equal in content to `strings.json` by a test |
| README for the current version, install from the Marketplace | `README.md` |
| OSI licence | `LICENSE` (MIT) |
| A release whose archive carries the signed files | `scripts/release.sh` (unchanged) |

The Home Assistant floor is `2025.1.0` because that is where the backup
manager's agent API appears (the backup reporter degrades gracefully before it)
and where the update-entity install path the client uses has been stable since
2024.11. It was chosen from reading the code, not from running the client on
older versions: nobody has, so say so if a house on 2024.x reports a problem.

Neither check can run in the development environment (Home Assistant is
not installed there), so the workflow is the only real check. It has passed
on every pull request and push to `main` since it was added, and by hand on
2026-12-16 (section 3c). The two things that were expected to need a look
both passed: hassfest accepts `marketplace` under `after_dependencies`, and
the HACS `brands` check accepts the `brand/` folder.

---

## 3. Your checklist, in order

### a. Repository settings (the `topics` and `description` checks)

```bash
gh repo edit straplocked/ha-client \
  --description "Home Assistant integration that reports to your installer's HA Dispatch dashboard, with every remote action approved by you first" \
  --add-topic home-assistant \
  --add-topic hacs \
  --add-topic homeassistant-integration \
  --add-topic custom-component
gh repo view straplocked/ha-client --json hasIssuesEnabled,description,repositoryTopics,licenseInfo
```

Confirm in the output: issues enabled, a description, topics present, and
`licenseInfo.key` is `mit` (not `NOASSERTION`).

### b. Merge this work to `main`

The validation workflow only runs from `main`. Merging the integration branch
is a separate decision from this checklist.

### c. Run the validation once, by hand

```bash
gh workflow run validate.yml --repo straplocked/ha-client --ref main
gh run list --workflow validate.yml --repo straplocked/ha-client --limit 3
```

Both jobs (**HACS validation**, **Hassfest**) must be green, with **no
`ignore:` key** in the HACS step. Copy the URL of each green run: the PR
template asks for them.

### d. Brands

Nothing to submit. Since Home Assistant 2026.3 the images in `brand/` are
used directly. Do **not** open a pull request to `home-assistant/brands`. If
the HACS `brands` check nevertheless fails on the first run, say what it says
and fix the folder; do not add `brands` to an `ignore:`, because the catalog
requires every check to pass unless agreed otherwise with its maintainers.

### e. Cut a full release (not just a tag)

The catalog and the self-updater both read GitHub releases. Use the existing
tooling, which signs the archive with the key you hold:

```bash
git switch main && git pull
git tag "v$(cat VERSION)" && git push origin "v$(cat VERSION)"
./scripts/release.sh --key hadc-signing.key --key-id hadc-2026-01 --publish
```

Check that the release shows `ha_dispatch_client.zip`, `.zip.sha256` and
`.zip.sig`. The tag must equal `v` plus `VERSION` (for example `v1.14.1`),
which is also the `manifest.json` version. Run the validation again
afterwards; the HACS action reads the latest release.

### f. The pull request to `hacs/default`

1. Fork <https://github.com/hacs/default> **from your personal account**
   (not an organisation: the PR must stay editable).
2. In the fork, branch from `master`; do not commit to `master`.
3. Edit the file named `integration`. It is a JSON array of `"owner/repo"`
   strings in case-insensitive alphabetical order. Insert
   `"straplocked/ha-client",` in its sorted place, not at the end, with the
   same two-space indent and trailing comma as its neighbours. Nothing else
   in the file changes (the lint checks reject unsorted or invalid JSON).
4. Open the PR as a **draft** first, fill in the template, then mark it ready.
   Do not request reviews (the template says not to); a review can take
   months.

Title: `Add straplocked/ha-client`

Body: the template's own text, with its boxes ticked only where true and its
three links filled in (hacs/default#16596 was opened with this text and the
real job URLs):

```text
## Checklist

- [x] I've read the publishing documentation.
- [x] I've added the HACS action to my repository.
- [x] (For integrations only) I've added the hassfest action to my repository.
- [x] The actions are passing without any disabled checks in my repository.
- [x] I've added a link to the action run on my repository below in the links section.
- [x] I've created a new release of the repository after the validation actions were run successfully.

## Links

Link to current release: <https://github.com/straplocked/ha-client/releases/tag/v1.14.1>
Link to successful HACS action (without the `ignore` key): <URL of the HACS validation job>
Link to successful hassfest action (if integration): <URL of the Hassfest job>

Brand images ship inside the integration (`custom_components/ha_dispatch_client/brand/`),
so there is no brands-repository entry.
```

(The template's checklist items carry links to the publishing documentation;
keep them as the template has them.) Do not tick a box that is not true: a
misrepresented statement closes the PR without notice.

The catalog's own checks then run on the PR (sorted, JSON schema, owner,
releases, core-domain conflict, HACS action, hassfest and others). A run on
the draft is cancelled when the PR is marked ready and shows as failed; the
run that replaces it is the one that counts.

### g. After it merges

The repository is picked up on the catalog's next scheduled scan. Then
confirm that **HA Dispatch Client** is found by name in the Marketplace on a
Home Assistant 2026.11 install, and that installing from it and then taking a
self-update leaves the Marketplace showing the new version installed (the
sync in `community_store.py` is what does this).

---

## 4. Open questions for the owner

- **`zip_release`.** `hacs.json` names `ha_dispatch_client.zip` but does not
  set `zip_release: true`, so the Marketplace installs the files from the tag
  and ignores `filename`. Setting `zip_release: true` would make it install
  exactly the signed archive attached to the release, at the cost that a
  release without the asset breaks catalog installs. It was left as it was in
  this batch because it changes what every existing custom-repository install
  downloads.
- **Floor.** `2025.1.0` (section 2). Raise it if you only support recent
  releases.
- **Workflow actions are on moving refs** (`hacs/action@main`,
  `home-assistant/actions/hassfest@master`, as their documentation shows). Pin
  them to a release once the first run is green if you prefer.
