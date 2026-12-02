# Changelog

Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- External trigger in `disparador/`: Cloudflare Worker on cron `41 */6 * * *` that dispatches `update.yml` via `workflow_dispatch` using `GH_DISPATCH_TOKEN`, with a 15 s fetch timeout and 2 retries on 5xx or network failure (`status < 500` is not retried). Activation guide in `disparador/README.md`.
- Wrangler config pinned to `4.170.0` with `workers_dev = false` and `preview_urls = false`.
- Watchdog in `update.yml`: on `schedule` events, fails if no `workflow_dispatch` run exists or the latest one is older than 43,200 s (12 h). Alerts appear 16 h 42 min or 22 h 42 min after the last successful `workflow_dispatch` (about 17 to 23 hours).
- Preview mode in `update.yml`: boolean `workflow_dispatch` input `preview` (default `false`). When true, the job runs on any ref, uploads the `preview-svgs` artifact, and does not commit. The watchdog ignores those runs.
- Card rows: `Hobbies`, `Repos` with `Contributed`, `Stars`, `Followers`, `Commits (12m)`, `Pull Requests (12m)`, and `Top Languages`.

### Changed

- Left scene scales with card height (`s=(H-44)/260`, anchored to the ground); card height ranges from 350 to 570 px. Scale test uses `n=17`.
- `ML` and `Quantum` labels renamed to `Python Libraries` and `Quantum Libraries` (`Qiskit`, `PennyLane`).
- `update.yml`: backup cron changed from `17 */6 * * *` to `23 5,17 * * *`, with `timeout-minutes: 10` and `actions: read` permission.
- `update.yml`: fails if `PROFILE_TOKEN` is empty (no fallback to `GITHUB_TOKEN`).
- `update.py` `TITLE` and `README.md` img `alt` updated in English to describe the scene, profile fields, hobbies, and GitHub stats.

### Fixed

- `update.py`: GraphQL pagination stops if `endCursor` is missing.
- `update.py`: PR query returning GraphQL errors is omitted instead of failing or publishing partial data.
- `update.py`: a `null` `totalCount` is not published as `None`.
