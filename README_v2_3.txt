SUBSEAWATCH v2.3 - TECHNOLOGY + BID MATRIX tabs

Copy into your repo folder (sw-repo):
  pages\technology.html   competitor technology deep dive (your "2. tfmc_deepdive.html")
  pages\bid-matrix.html   regional bid strategy matrix (your "4. tfmc-bid-matrix-regional .html")
  generate_pages.py       shared nav bar + renders the static tabs
  apply_v2_3.py           one-time patch for dashboard, analytics, pipeline, workflow, publish_local.bat

Then:  python apply_v2_3.py
To edit a tab later: change the file in pages\ and push.
To add a tab: put a new .html in pages\ and add one row to TABS in generate_pages.py.
