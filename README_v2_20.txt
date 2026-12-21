SUBSEAWATCH v2.20 - freshness guard
Copy freshness.py, test_freshness.py, apply_v2_20.py into sw-repo (needs v2.9 and v2.19), then:
  python apply_v2_20.py ; python test_freshness.py ; python run_pipeline.py --source rss --serve 8000
If the workflow step could not be added automatically, add this to .github/workflows/update-dashboard.yml:
  1) under permissions:   issues: write
  2) add data/run_status.json to the 'git add' line
  3) a step before 'Save updated store + docs' that runs:  python freshness.py check --md freshness.md   (see apply_v2_20.py, STEP)
