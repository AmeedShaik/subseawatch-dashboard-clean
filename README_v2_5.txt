SUBSEAWATCH v2.5 - same fonts + same top bar on all four pages

Copy into sw-repo:
  generate_pages.py   replaces the v2.4 file (adds the shared typography)
  apply_v2_5.py       one-time patch so ANALYTICS uses the shared top bar
Then: python apply_v2_5.py

Fonts: text + headings = Segoe UI (system UI on non-Windows)
       labels / nav / tags / numbers = Cascadia Mono / Consolas
Change them in one place: SW_SANS and SW_MONO at the top of the theme block in generate_pages.py.
Your files in pages\ are not modified - fonts are remapped when the pages are published.
