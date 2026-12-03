# Agent Instructions

## Critical Safety Rules

This is the **foundational data layer** for the entire SteerSpec platform. Merging to
`main` triggers a release that publishes rules and schemas to steerspec.dev. Treat every
merge to `main` as a production deploy.

**Hard stops — never violate these:**

1. **Never manually edit JSON entity files without human approval.** Use strspc-CLI
   commands when available. When manual edits are the only option (CLI doesn't support
   the operation yet), get explicit approval first.
2. **Never modify hand-maintained axiom schemas** (`bootstrap.schema.json`,
   `realm.v1.schema.json`) without explicit human approval — these are bootstrap
   trust anchors. The one exception is their top-level `x-steerspec-core-version` release stamp,
   which `tools/build-schema.py` rewrites from `realm.version`.
3. **Never delete, renumber, or reuse rule IDs.** Immutability is non-negotiable.
4. **Never commit directly to `main`.** All changes go through feature branch →
   `develop` → `main` PRs.
5. **Never force-push** to `main` or `develop`.

## Rule Manager Specification

The canonical spec lives in strspc-manager:
[`docs/SPEC.md`](https://github.com/SteerSpec/strspc-manager/blob/main/docs/SPEC.md).

This repo (strspc-rules) is the **data layer** — it defines the rules and schemas.
strspc-manager is the **engine layer** — it implements the spec.

## Self-Referential Rules

The rules in this repository govern themselves. When modifying any file under `rules/`,
the rules defined in this repository apply to those modifications. The JSON entity files
(e.g., `KWRD.json`, `RUL.json`, `RLIFRMT.json`) are the source of truth — keywords such
as MUST, SHOULD, and MAY have the precise semantics defined in `KWRD.json`. Rule structure,
lifecycle states, versioning, and immutability constraints are defined across the entity files.

This is intentional and circular: the specification is its own first consumer.

## Mutation Policy — CLI-First

The strspc-CLI is the intended interface for mutating rules and realms. It enforces
constraints (ID sequencing, state transitions, hash computation) that manual edits can
violate. **Always prefer CLI commands over direct JSON editing.**

### Available CLI commands

Use a current `strspc`: CI installs the latest release.

- Realm management: `strspc realm init`, `strspc realm add`, `strspc realm validate`,
  `strspc realm dep add/remove`
- Rule lifecycle: `strspc rule add/update/promote/retire/terminate/abandon/supersede --dir rules/core`
  (bumps `rule_set.version`, refreshes the timestamp and recomputes the hash). The entity
  may be a sub-entity (`ENTUQID`, `RULST`, `RLMMNFST`, `SPCFG*`, …)
- Notes: `strspc note add/update`
- Sub-entities: `strspc entity add <EUID> --parent <ENTITY> --title <title>`
- Validation: `strspc lint`, `strspc render`
- PR validation: `strspc diff --base <ref>` (rejects skipped lifecycle states, e.g.
  Draft → Implemented in a single PR; promote D → P and P → I in separate PRs)

After a rule change, run `python3 tools/build-schema.py` and commit the regenerated schemas
if they changed.

### Still manual (with human approval)

The CLI covers rules, notes and new sub-entities, so none of these is edited by hand. Edit
an entity file by hand only for a change the CLI has no command for, such as an entity's
`title` or `description`:

1. Edit the JSON, bump the file's `rule_set.version` (semver) and refresh its
   `rule_set.timestamp`: `strspc diff` requires both for any change to an entity file
2. Run `python3 tools/compute-hash.py rules/core/<FILE>.json` — recompute the file hash
3. Run `python3 tools/build-schema.py` and commit the regenerated schemas if they changed
4. Run `strspc diff rules/core --base origin/develop` and `strspc realm validate rules/core/ --recursive --strict --core`

## Rule Authoring Constraints

**Identifiers are permanent.**
Rule IDs (`[ENTITY-NNN.N/STATE]`) MUST NOT be reused once assigned, even after the rule is
deprecated or terminated. Assign the next sequential number.

**Draft is the only mutable state.**
Rules in Draft (`/D`) may be edited freely. Once a rule advances to Published (`/P`) or beyond,
it is immutable. Introduce changes by superseding with a new rule, not by editing the old one.

**Rule set versioning is mandatory.**
Every entity's `rule_set.version` MUST bump (semver) when any rule changes. Update
`rule_set.timestamp` and recompute `rule_set.hash` with `tools/compute-hash.py`.

**One statement per rule.**
Each rule MUST be expressed as a single phrase. Use Notes for context, rationale, or examples.

## JSON Entity System

Rules are stored as **JSON entity files** (`ENT.json`, `KWRD.json`, `NTE.json`, etc.)
validated against a JSON Schema. JSON is the sole source of truth — no Markdown rule
files are maintained in this repo.

The schema lives in `rules/core/_schema/`:

- `entity.v1.schema.json` — full schema, **generated** by `tools/build-schema.py` from the
  rules themselves (self-recursive: rules define the schema that validates the rules).
- `bootstrap.schema.json` — minimal hand-maintained axiom schema used by CI.
- `realm.v1.schema.json` — hand-maintained axiom schema for realm manifests.

Every schema there carries a top-level `"x-steerspec-core-version": "X.Y.Z"`, the
`realm.version` of `rules/core/realm.json`, so a copy vendored into another realm shows which
core release it came from. JSON Schema 2020-12 ignores unknown keywords for validation, and
the `x-` prefix marks an extension. Ajv's strict mode rejects unknown keywords, so an Ajv user
needs `strict: false` or `ajv.addKeyword("x-steerspec-core-version")`.
`tools/build-schema.py` writes it (`tools/schema_stamp.py`), and `--check` fails when a stamp
doesn't match, so bumping `realm.version` means running `tools/build-schema.py` too.

### Python Tooling

| Script | Purpose |
| ------ | ------- |
| `tools/build-schema.py` | Generates `entity.v1.schema.json` from the rules; `--check` validates without overwriting |
| `tools/compute-hash.py` | Computes Blake3 content hashes for `rule_set.hash` fields |

### Python Code Quality

All Python files are linted with [Ruff](https://docs.astral.sh/ruff/) (configured in
`pyproject.toml`). Before committing Python changes:

```bash
ruff check .              # lint
ruff format --check .     # format check (use `ruff format .` to auto-fix)
```

## Commit Format

All commits MUST follow the [Conventional Commits](https://www.conventionalcommits.org/) specification
(enforced by commitlint on commit-msg hook and in CI):

```text
<type>[optional scope][optional !]: <description>
```

Allowed types: `feat`, `fix`, `docs`, `chore`, `ci`, `refactor`, `style`, `revert`, `test`, `perf`

Max header length: 120 characters.

Install the hook locally:

```bash
pip install pre-commit
pre-commit install --hook-type commit-msg
pre-commit install  # also install the pre-commit stage hooks
```

## Workflow

- Feature branches → `develop` via PR, squashed, so the PR title is the commit.
  `develop` → `main` via PR for releases, with a merge commit. Rulesets enforce both.
- Use `bd` (beads) for ALL task tracking — no markdown TODOs.
- CI gates every PR — the `rules`, `check`, `lint-commits`, `lint-python` and `lint` jobs
  (`ci.yml`), the `build-schema` job (`build-schema.yml`) and the `pr-title` job
  (`pr-title.yml`) must all pass.
- To release: bump `realm.version` in `rules/core/realm.json` in its own PR into `develop`
  (see Versioning), then open a PR from `develop` to `main`. On merge, the release workflow
  tags `v<realm.version>`, publishes the GitHub release and deploys rules to steerspec.dev
  via strspc-www. If that tag already exists the workflow skips the release, so docs-only
  and promotion merges stay green.
- After a new tag, the release workflow calls `pin-consumers.yml`, which opens
  `chore(rules): pin dev.steerspec.core to X.Y.Z` PRs in strspc-manager, strspc-CLI,
  strspc-sync, strspc-spec, strspc-pr-review, strspc-cloud and strspc-marketing and closes
  their older pin PRs. Each PR also syncs the consumer's `rules/_schema/` with the tag and recomputes the
  manifest hash of a `rules/realm.json` that has one. To (re)open them for an
  existing tag: `gh workflow run pin-consumers.yml --ref main -f tag=vX.Y.Z`. When a
  consumer starts pinning core in a new file, add it to the matrix there; the job fails
  on pins outside the list.

## Versioning

The realm version **is** the release tag: `rules/core/realm.json` `realm.version` `1.6.0`
is released as `v1.6.0`, and dependent realms pin `dev.steerspec.core@1.6.0`.

Bump it (semver) in its own PR into `develop`, titled
`chore(release): bump realm.version to X.Y.Z`, once the changes it releases have merged.
That PR carries `rules/core/realm.json` and the four schema stamps that
`tools/build-schema.py` rewrites, and nothing else. A PR that adds a rule or a schema
capability doesn't bump the version. Never release without a bump.

## Non-Interactive Shell Commands

**ALWAYS use non-interactive flags** to avoid hanging on confirmation prompts:

```bash
cp -f source dest       # NOT: cp source dest
mv -f source dest       # NOT: mv source dest
rm -f file              # NOT: rm file
rm -rf directory        # NOT: rm -r directory
```

<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:custom -->

## Issue Tracking with bd (beads)

This project uses **bd (beads)** for ALL issue tracking. Do NOT use markdown TODOs,
task lists, or other tracking methods.

### Essential Commands

```bash
bd ready                                    # find unblocked work
bd create "Title" --description="..." -t task -p 2  # create issue
bd update <id> --claim                      # claim work
bd close <id> --reason "Done"               # complete work
```

## Landing the Plane (Session Completion)

**When ending a work session**, you MUST complete ALL steps below. Work is NOT complete
until `git push` succeeds.

1. **File issues for remaining work** — create issues for anything that needs follow-up
2. **Run quality gates** (if code changed) — linters, schema check, hash verification
3. **Update issue status** — close finished work, update in-progress items
4. **PUSH TO REMOTE** — this is MANDATORY:

   ```bash
   git pull --rebase
   bd dolt push
   git push
   git status  # MUST show "up to date with origin"
   ```

5. **Verify** — all changes committed AND pushed
6. **Hand off** — provide context for next session

Work is NOT complete until `git push` succeeds. NEVER stop before pushing.

<!-- END BEADS INTEGRATION -->
