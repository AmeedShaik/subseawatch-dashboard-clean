"""
sw_labels.py - SUBSEAWATCH v2.9: show "TechnipFMC" instead of the ticker "FTI" on every page.
Display only: data, filters and URLs keep the internal code "FTI", so nothing else changes.
Works on text drawn later by the page's own scripts (charts, tables, filters) too.
"""
MARK = "<!--sw-labels-->"
FROM, TO = "FTI", "TechnipFMC"
JS = r"""<script>
(function(){
const T=/\bFTI\b/,R=/\bFTI\b/g,TO='TechnipFMC',SKIP={SCRIPT:1,STYLE:1,TEXTAREA:1,CODE:1,PRE:1,NOSCRIPT:1};
function fix(n){
  if(!n)return;
  if(n.nodeType===3){const p=n.parentNode;if(p&&SKIP[p.nodeName])return;
    if(T.test(n.nodeValue))n.nodeValue=n.nodeValue.replace(R,TO);return;}
  if(n.nodeType!==1||SKIP[n.nodeName])return;
  ['placeholder','title','aria-label'].forEach(a=>{const v=n.getAttribute(a);if(v&&T.test(v))n.setAttribute(a,v.replace(R,TO));});
  for(let c=n.firstChild;c;c=c.nextSibling)fix(c);
}
fix(document.body);
new MutationObserver(ms=>ms.forEach(m=>{if(m.type==='characterData')fix(m.target);else m.addedNodes.forEach(fix);}))
  .observe(document.body,{childList:true,subtree:true,characterData:true});
})();
</script>"""


def relabel(html):
    if MARK in html:
        return html
    i = html.lower().rfind("</body>")
    block = MARK + JS
    return html[:i] + block + "\n" + html[i:] if i >= 0 else html + block
