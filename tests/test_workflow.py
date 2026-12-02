"""Verificaciones estáticas de .github/workflows/update.yml y disparador/wrangler.toml."""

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
        self.assertIn("if: github.ref == 'refs/heads/main'", text)
        self.assertIn("Fail when PROFILE_TOKEN is empty", text)
        self.assertIn("::error::PROFILE_TOKEN is empty", text)
        self.assertIn("GH_TOKEN: ${{ secrets.PROFILE_TOKEN }}", text)
        self.assertNotIn("secrets.GITHUB_TOKEN", text)

        commit_pos = text.index("- name: Commit")
        watchdog_pos = text.index("- name: Watchdog")
        self.assertGreater(watchdog_pos, commit_pos)

        watchdog = text[watchdog_pos:]
        self.assertIn("if: github.event_name == 'schedule'", watchdog)
        self.assertIn("GH_TOKEN: ${{ github.token }}", watchdog)
        self.assertIn("event=workflow_dispatch&per_page=1", watchdog)
        self.assertIn("date -u -d", watchdog)
        self.assertIn("43200", watchdog)
        self.assertIn("::error::", watchdog)
        self.assertIn("exit 1", watchdog)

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
