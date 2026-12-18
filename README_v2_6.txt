SUBSEAWATCH v2.6 - data-driven scorecards + content refresh (18 Dec 2026)

Copy into sw-repo (overwrite):
  scorecards.py, test_scorecards.py, apply_v2_6.py
  pages\technology.html, pages\bid-matrix.html      (outdated content updated)
  data\bid_matrix.csv, data\tech_scores.csv, data\report_meta.json
Then: python apply_v2_6.py

Edit scores in data\*.csv (Excel is fine - keep it saved as CSV UTF-8).
After a review, set the dates in data\report_meta.json.
