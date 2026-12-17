# SUBSEAWATCH — Competitor Intelligence Terminal

Pipeline: `scrapers(_pro).py -> classify.py -> store.py -> generate_dashboard.py`
Live site: `docs/index.html` (published by GitHub Pages).

> Internal prototype. Confirm approval before making the repo/site public.

## Fresh GitHub setup
1. Create an **empty** repo `subseawatch-dashboard` (no README / .gitignore / license).
2. Unzip this package, open the folder, double-click **`push_to_github.bat`**
   (or upload *all* files incl. the hidden `.github` folder via drag-and-drop).
3. **Settings → Actions → General**: *Allow all actions* + *Read and write permissions* → Save.
4. **Settings → Pages → Source: GitHub Actions**.
5. **Actions → Update SUBSEAWATCH dashboard → Run workflow**. When *build* and *deploy* are green:
   `https://<user>.github.io/subseawatch-dashboard/`

No Actions available? Set **Pages → Deploy from a branch → main → /docs**. `docs/index.html`
is already pre-rendered (275 items); refresh it with `publish_local.bat`.

## Local (Windows)
| File | Does |
|---|---|
| `setup.bat` | Creates `.venv`, installs packages, runs self-test |
| `run_dashboard.bat` | Scrape + open http://localhost:8000/dashboard.html |
| `rerender_only.bat` | Re-render from `data/awards.json` |
| `publish_local.bat` | Build locally, copy to `docs/`, push |

## Options
`python run_pipeline.py [--source rss|primary] [--no-scrape] [--serve 8000]`

Fields are keyword-extracted first-pass values; verify against the source link.
