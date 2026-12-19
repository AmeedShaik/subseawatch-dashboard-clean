SUBSEAWATCH v2.13 - OPPORTUNITIES tab (fifth tab)

Copy into sw-repo:  opportunities.py, test_opportunities.py, apply_v2_13.py, data\opportunities.csv, data\opportunity_bidders.csv
Then:  python apply_v2_13.py ; python test_opportunities.py ; python run_pipeline.py --no-scrape --serve 8000
Open http://localhost:8000/opportunities.html

Edit your pipeline in Excel (CSV UTF-8):
  data\opportunities.csv        one row per project: stage, next milestone/date, scope, tfmc_status/owner/action, source, as_of
  data\opportunity_bidders.csv  one row per piece of evidence about a bidder (signal, reason, source)
Signals: awarded_this_project 5, loi 5, alliance_framework 4, pre_feed_feed 4, preferred_supplier 3, incumbent_in_field 3,
         local_presence 2, constraint -2  (override with the weight column)
