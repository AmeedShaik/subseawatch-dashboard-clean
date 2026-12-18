"""
apply_v2_10.py - SUBSEAWATCH v2.10: "SUBSEA MARKET - MAJOR NEWS WORLDWIDE" beside the news feed.
Run once from the repo folder (sw-repo), after v2.9:   python apply_v2_10.py
Layout: [ Award & Corporate News (wide) ] [ Subsea Market panel (400px, stays in view while scrolling) ]
On screens narrower than 1100px the panel drops back below the feed.
Change the panel width in market_news.py:  grid-template-columns:minmax(0,1fr) 400px
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "market_news.py")

JS_OLD = re.compile(
    r"const host=fl\?\(fl\.closest\('\.card'\)\|\|fl\.parentNode\):null;"
    r"const root=document\.createElement\('section'\);root\.className='swm';root\.id='swMarket';\s*"
    r"if\(host&&host\.parentNode\)host\.parentNode\.insertBefore\(root,host\.nextSibling\);"
    r"else\(document\.querySelector\('\.wrap'\)\|\|document\.body\)\.appendChild\(root\);")
JS_NEW = ("const host=fl?(fl.closest('.card')||fl.parentNode):null;"
          "const root=document.createElement('section');root.className='swm';root.id='swMarket';\n"
          "if(host&&host.parentNode){const cols=document.createElement('div');cols.className='swm-cols';"
          "host.parentNode.insertBefore(cols,host);cols.appendChild(host);cols.appendChild(root);}"
          "else(document.querySelector('.wrap')||document.body).appendChild(root);")

CSS_OLD = "@media(max-width:600px){.swm .it{grid-template-columns:1fr;gap:2px}}"
CSS_NEW = """/* v2.10 side-by-side layout */
.swm-cols{display:grid;grid-template-columns:minmax(0,1fr) 400px;gap:18px;align-items:start}
.swm-cols>.card{margin:0}
.swm-cols .swm{margin:0;position:sticky;top:12px;max-height:calc(100vh - 24px);overflow-y:auto;scrollbar-width:thin;box-sizing:border-box}
.swm-cols .swm .it,.swm-cols .swm .top .it{grid-template-columns:1fr;gap:2px;padding:9px 0}
.swm-cols .swm .top .it{padding:5px 0}
.swm-cols .swm .d{font-size:11px}
.swm-cols .swm input{min-width:0;width:100%;flex:1 1 100%}
@media(max-width:1100px){.swm-cols{grid-template-columns:1fr}.swm-cols .swm{position:static;max-height:none;margin-top:18px}}
@media(max-width:600px){.swm .it{grid-template-columns:1fr;gap:2px}}"""


def main():
    if not os.path.exists(P):
        sys.exit("market_news.py not found - apply v2.9 first.")
    s = open(P, encoding="utf-8").read()
    if "swm-cols" in s:
        print("market_news.py: already patched"); return
    s, n1 = JS_OLD.subn(lambda m: JS_NEW, s, count=1)
    if n1 != 1:
        sys.exit("market_news.py: the placement code was not found (file edited by hand?). No changes written.")
    if CSS_OLD not in s:
        sys.exit("market_news.py: the stylesheet line was not found. No changes written.")
    s = s.replace(CSS_OLD, CSS_NEW, 1)
    open(P, "w", encoding="utf-8").write(s)
    print("market_news.py: patched (market panel now beside the news feed)")
    print("Test:  python run_pipeline.py --no-scrape --serve 8000")


if __name__ == "__main__":
    main()
