# External Trigger for `update.yml`

Cloudflare Worker with a Cron Trigger. It dispatches `update.yml` on `dakuar/dakuar` via `workflow_dispatch`.

## Why it exists

GitHub's `schedule` cron skipped runs. Between Nov 18 and Dec 1, 29 of 54 expected triggers did not run. On Dec 1, the card went about 20 h without updating. GitHub documents that `schedule` can be delayed or skipped under load. The exact cause of each gap could not be proven.

## What it does

- Every 6 h, sends `POST https://api.github.com/repos/dakuar/dakuar/actions/workflows/update.yml/dispatches` with `{"ref":"main"}`.
- Expects status `204`.
- Uses a 15 s fetch timeout.
- Retries 2 times (at 1 s and 2 s) only on 5xx or network failure.
- Does not retry `status < 500`: the Worker throws an error.
- Reads the token from `GH_DISPATCH_TOKEN`. The token is never logged.

## Schedules (UTC)

| Component | Cron | Times (UTC) |
|---|---|---|
| Cloudflare Worker (`wrangler.toml`) | `41 */6 * * *` | 00:41, 06:41, 12:41, 18:41 |
| GitHub backup (`update.yml`) | `23 5,17 * * *` | 05:23, 17:23 |

## Watchdog

A step in `update.yml` that runs only on `schedule` events.

1. Looks at the last 30 `workflow_dispatch` runs on `main` (`branch=main`, `per_page=30`). It keeps only runs with `head_branch == main`, `conclusion` other than `skipped`, and a title or name that does not contain `(preview)`. It then uses the most recent of those. Cancelled or failed runs still count; only `skipped` and preview runs are excluded.
2. Fails if none exists, or if the latest one is older than 43,200 s (12 h).
3. Runs after regenerating the card. GitHub emails on workflow failure.

Because checks run every 12 h (05:23 and 17:23 UTC) and dispatches run at 00:41, 06:41, 12:41, and 18:41 UTC, the first check after a stall can still be under 12 h (10 h 42 min after the last dispatch) and stay green. The job then goes red on the next check (22 h 42 min). The other alignment goes red at 16 h 42 min. So an alert appears 16 h 42 min or 22 h 42 min after the last qualifying main `workflow_dispatch` (about 17 to 23 hours), not within 12 hours.

A manual dispatch resets the clock. If no `workflow_dispatch` has ever run, the first `schedule` run goes red.

## Preview mode

`update.yml` has a boolean `workflow_dispatch` input named `preview` (default `false`). When `preview` is `true`:

- The job runs on any ref, not only `main`.
- It writes the SVGs and uploads them as the `preview-svgs` artifact (`dark_mode.svg` and `light_mode.svg`). The artifact is kept for 7 days (`retention-days: 7`).
- It does not commit or push.
- The run is named `Update profile (preview)`, so the watchdog ignores it.
- It uses its own concurrency group, `update-profile-preview-<run_id>`. Other runs stay in `update-profile`. `cancel-in-progress` is `false`, so a preview cannot cancel a main run.

`PROFILE_TOKEN` is still required. The Worker does not set this input; it still posts only `{"ref":"main"}`.

Run a preview from a branch (**not verified**):

```sh
gh workflow run update.yml --ref <branch> -f preview=true --repo dakuar/dakuar
```

Download the artifact (**not verified**):

```sh
gh run download <run-id> -n preview-svgs --repo dakuar/dakuar
```

A `workflow_dispatch` with `preview` false or omitted, on a ref other than `main`, is skipped.


## Activation

Deploy the Worker and set `GH_DISPATCH_TOKEN` **before** merging the PR (after QA sign-off and PR approval). If activation happens after the merge, the first scheduled runs will go red; that is expected until a `workflow_dispatch` exists and is less than 12 hours old.

These commands were not run here: **not verified**.

1. In GitHub, create a fine-grained PAT:
   - Repository access: only `dakuar/dakuar`.
   - Permission: `Actions: Read and write` (`Metadata: Read` is added automatically).
   - Expiration: 90 days.
2. From `disparador/`, store the secret (**not verified**):
   ```sh
   npx wrangler@4.170.0 secret put GH_DISPATCH_TOKEN
   ```
   When prompted, paste `<secret-value>`.
3. Deploy (**not verified**):
   ```sh
   npx wrangler@4.170.0 deploy
   ```
4. Smoke test (**not verified**): trigger the Worker once from the Cloudflare dashboard and check for a new run:
   ```sh
   gh run list --workflow update.yml --event workflow_dispatch --repo dakuar/dakuar
   ```

Never put the token in the repo, `wrangler.toml`, or chat.

## Token renewal

The PAT expires at 90 days. Renew early (reminder on day 75):

1. Create a new PAT with the same permissions.
2. Run `npx wrangler@4.170.0 secret put GH_DISPATCH_TOKEN` with `<secret-value>`.
3. Revoke the old PAT.

No code changes needed. If the token expires early, the watchdog catches it 16 h 42 min or 22 h 42 min after the last qualifying main `workflow_dispatch` (about 17 to 23 hours).

## Local tests

```sh
cd disparador && node --test
```

Result on this branch: 8 tests, all pass.

## Deactivate

Delete the Worker with `npx wrangler@4.170.0 delete` (**not verified**) and revoke the PAT. The GitHub backup cron stays active with its usual limited reliability.
