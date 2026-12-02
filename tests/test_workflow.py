"""Verificaciones estáticas de .github/workflows/update.yml, disparador/wrangler.toml y disparador/worker.mjs."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WorkflowConfigTest(unittest.TestCase):
    def test_update_workflow(self):
        text = (ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", text)
        self.assertIn('cron: "23 5,17 * * *"', text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("timeout-minutes: 10", text)
        self.assertIn("contents: write", text)
        self.assertIn("actions: read", text)
        self.assertNotIn("actions: write", text)
        self.assertIn("Fail when PROFILE_TOKEN is empty", text)
        self.assertIn("::error::PROFILE_TOKEN is empty", text)
        self.assertIn("GH_TOKEN: ${{ secrets.PROFILE_TOKEN }}", text)
        self.assertNotIn("secrets.GITHUB_TOKEN", text)

        run_name_match = re.search(r"^run-name:\s*(.+)$", text, re.MULTILINE)
        self.assertIsNotNone(run_name_match)
        self.assertIn("inputs.preview", run_name_match.group(1))
        self.assertIn("(preview)", run_name_match.group(1))

        dispatch_pos = text.index("workflow_dispatch:")
        push_pos = text.index("  push:")
        dispatch_block = text[dispatch_pos:push_pos]
        self.assertIn("inputs:", dispatch_block)
        self.assertIn("preview:", dispatch_block)
        self.assertIn("type: boolean", dispatch_block)
        self.assertIn("default: false", dispatch_block)

        jobs_pos = text.index("jobs:")
        steps_pos = text.index("steps:")
        job_header = text[jobs_pos:steps_pos]
        self.assertIn("github.ref == 'refs/heads/main'", job_header)
        self.assertIn("||", job_header)
        self.assertIn("workflow_dispatch", job_header)
        self.assertIn("inputs.preview", job_header)

        commit_pos = text.index("- name: Commit")
        upload_pos = text.index("- name: Upload preview")
        watchdog_pos = text.index("- name: Watchdog")
        self.assertLess(commit_pos, upload_pos)
        self.assertLess(upload_pos, watchdog_pos)

        commit_step = text[commit_pos:upload_pos]
        commit_if = re.search(r"^\s*if:\s*(.+)$", commit_step, re.MULTILINE)
        self.assertIsNotNone(commit_if)
        self.assertIn("!", commit_if.group(1))
        self.assertIn("inputs.preview", commit_if.group(1))
        self.assertIn("git commit", commit_step)
        self.assertIn("git pull --rebase", commit_step)
        self.assertIn("git push", commit_step)

        upload_step = text[upload_pos:watchdog_pos]
        upload_if = re.search(r"^\s*if:\s*(.+)$", upload_step, re.MULTILINE)
        self.assertIsNotNone(upload_if)
        self.assertNotIn("!", upload_if.group(1))
        self.assertIn("workflow_dispatch", upload_if.group(1))
        self.assertIn("inputs.preview", upload_if.group(1))
        self.assertIn("uses: actions/upload-artifact@v4", upload_step)
        self.assertIn("dark_mode.svg", upload_step)
        self.assertIn("light_mode.svg", upload_step)

        watchdog = text[watchdog_pos:]
        self.assertIn("if: github.event_name == 'schedule'", watchdog)
        self.assertIn("GH_TOKEN: ${{ github.token }}", watchdog)
        self.assertIn("event=workflow_dispatch&branch=main&per_page=", watchdog)
        per_page_match = re.search(r"per_page=(\d+)", watchdog)
        self.assertIsNotNone(per_page_match)
        self.assertGreaterEqual(int(per_page_match.group(1)), 30)
        self.assertIn("(preview)", watchdog)
        self.assertIn("date -u -d", watchdog)
        self.assertIn("43200", watchdog)
        self.assertIn("::error::", watchdog)
        self.assertIn("exit 1", watchdog)

    def _workflow(self):
        return (ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")

    def test_preview_has_own_concurrency_group(self):
        group = re.search(r"^  group:\s*(.+)$", self._workflow(), re.MULTILINE).group(1)
        self.assertTrue(group.startswith("update-profile"))
        self.assertIn("inputs.preview", group)
        self.assertIn("github.run_id", group)
        self.assertIn("|| ''", group)

    def test_preview_artifact_and_credentials(self):
        text = self._workflow()
        self.assertIn("retention-days: 7", text)
        self.assertIn("if-no-files-found: error", text)
        self.assertIn(
            "persist-credentials: ${{ !(github.event_name == 'workflow_dispatch' && inputs.preview) }}",
            text,
        )

    @unittest.skipUnless(shutil.which("jq"), "jq no disponible")
    def test_watchdog_jq_picks_latest_real_main_dispatch(self):
        text = self._workflow()
        self.assertIn("branch=main", text)
        jq_filter = re.search(r"--jq '([^']*)'", text).group(1)
        runs = {"workflow_runs": [
            {"display_title": "Update profile (preview)", "head_branch": "main", "conclusion": "success", "created_at": "2026-12-01T06:00:00Z"},
            {"display_title": "Update profile", "head_branch": "feat/x", "conclusion": "success", "created_at": "2026-12-01T05:00:00Z"},
            {"display_title": "Update profile", "head_branch": "main", "conclusion": "skipped", "created_at": "2026-12-01T04:00:00Z"},
            {"display_title": "Update profile", "head_branch": "main", "conclusion": "success", "created_at": "2026-12-01T03:00:00Z"},
        ]}
        out = subprocess.run(["jq", "-r", jq_filter], input=json.dumps(runs), capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "2026-12-01T03:00:00Z")
        only_previews = {"workflow_runs": runs["workflow_runs"][:1]}
        out = subprocess.run(["jq", "-r", jq_filter], input=json.dumps(only_previews), capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "")

    def test_worker_does_not_enable_preview(self):
        text = (ROOT / "disparador" / "worker.mjs").read_text(encoding="utf-8")
        self.assertIn('JSON.stringify({ ref: "main" })', text)
        lowered = text.lower()
        for forbidden in ("preview: true", '"preview":true', '"preview": true'):
            self.assertNotIn(forbidden, lowered)

    def test_wrangler_toml(self):
        text = (ROOT / "disparador" / "wrangler.toml").read_text(encoding="utf-8")
        self.assertIn('name = "dakuar-disparador"', text)
        self.assertIn('main = "worker.mjs"', text)
        self.assertIn('compatibility_date = "2026-11-01"', text)
        self.assertIn("wrangler@4.170.0", text)
        self.assertIn("workers_dev = false", text)
        self.assertIn("preview_urls = false", text)
        self.assertIn('crons = ["41 */6 * * *"]', text)

        lowered = text.lower()
        for forbidden in ("token =", "account_id", "github_" + "pat_", "gh" + "p_"):
            self.assertNotIn(forbidden, lowered)

    def test_disparador_readme_pins_wrangler(self):
        text = (ROOT / "disparador" / "README.md").read_text(encoding="utf-8")
        self.assertIn("npx wrangler@4.170.0", text)
        self.assertNotIn("npx wrangler ", text)


if __name__ == "__main__":
    unittest.main()
