SUBSEAWATCH v2.21 - autopilot
Copy autopilot.py, test_autopilot.py, apply_v2_21.py into sw-repo (needs v2.8, v2.9, v2.19, v2.20), then:
  python apply_v2_21.py ; python test_autopilot.py ; python run_pipeline.py --source rss --serve 8000
On GitHub (Settings > Secrets and variables > Actions > Variables):
  SEC_CONTACT          your work email - the SEC requires a contact for automated access. Without it the SEC step is skipped.
  FRESHNESS_ASSIGNEES  optional: GitHub usernames, comma-separated, who receive the freshness alert (default: the repo owner).
What runs: autopilot.py reads TechnipFMC's earnings 8-K from SEC EDGAR (data/company_facts_auto.json) and collects the newest
headlines for watch items (data/watch_auto.json). Log: data/autopilot_log.json. Your own files are never overwritten.
To track another watch item add  "track": ["regex", "regex"]  to it in data/watch_items.json.
If the workflow could not be patched, the apply script prints the exact lines to add by hand.
