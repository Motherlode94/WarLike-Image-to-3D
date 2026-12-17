"""The single-file interface (index.html) and the policy that locks it to its own code."""
import base64
import hashlib
from pathlib import Path
import re

PAGE = Path(__file__).with_name("ui") / "index.html"
_BLOCK = {"script": re.compile(r"<script>(.*?)</script>", re.S), "style": re.compile(r"<style>(.*?)</style>", re.S)}
_META = re.compile(r'(<meta http-equiv="Content-Security-Policy" content=")([^"]*)(">)')

def _hash(html, tag):
    blocks = _BLOCK[tag].findall(html)
    if len(blocks) != 1:
        raise ValueError(f"index.html must contain exactly one inline <{tag}>")
    return "'sha256-" + base64.b64encode(hashlib.sha256(blocks[0].encode("utf-8")).digest()).decode() + "'"

def policy(html):
    """The page's policy: only its own inline script and style, no other origin."""
    return (f"default-src 'none'; script-src {_hash(html, 'script')}; style-src {_hash(html, 'style')}; "
            "img-src blob: data:; connect-src 'self'; base-uri 'none'; form-action 'none'")

def seal(html):
    """Return the page with its <meta> policy matching its current script and style."""
    if len(_META.findall(html)) != 1:
        raise ValueError("index.html must declare one Content-Security-Policy meta element")
    return _META.sub(lambda match: match.group(1) + policy(html) + match.group(3), html)

def load():
    """The packaged page and the header policy the local engine sends with it."""
    html = PAGE.read_text(encoding="utf-8")
    if seal(html) != html:
        raise ValueError("Packaged index.html is not sealed; run scripts/seal_page.py")
    # frame-ancestors only works as a header, so the engine adds it to the page's own policy.
    return html.encode("utf-8"), policy(html) + "; frame-ancestors 'none'"
