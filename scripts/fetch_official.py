"""Fetch an official *.gov.in page or PDF and save its text to data/go_pdfs/ (with the usual header).

Used by scripts/draft_scheme.py. Only public government text is handled here; nothing personal.

Safety rules:
- Only *.gov.in addresses, and every redirect must stay on *.gov.in.
- Certificates are always checked. Some government servers don't send their "intermediate" certificate
  ("unable to verify the first certificate"). Then we follow the certificate's AIA link(s) to download the
  missing intermediate(s), check with `openssl verify` that the chain really ends at a trusted root (certifi),
  and keep them in certs/gov_in_extra_chain.pem. They only help build the chain; they are never trusted on
  their own (partial chains are switched off).
- Only if that fails AND the host is in UNVERIFIED_TLS_HOSTS (empty today) is a page fetched without checking,
  and the saved file's header then says "tls: certificate not verified".
- PDFs: the text layer is used (pdftotext). Only a scan (almost no text) is OCR'd with local Tesseract, and its
  method says OCR, so its numbers stay needs_confirmation.
"""
import datetime as dt
import html
import re
import socket
import ssl
import subprocess
import tempfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import certifi
import httpx

from app.eligibility.engine import is_official_url
from app.rag.store import PAGE_BREAK, SOURCES_DIR, parse_source

ROOT = Path(__file__).resolve().parent.parent
EXTRA_CHAIN = ROOT / "certs" / "gov_in_extra_chain.pem"
# Last resort only, by name: hosts whose certificate can't be checked even after the AIA fix. Empty on purpose.
UNVERIFIED_TLS_HOSTS: frozenset[str] = frozenset()
TLS_NOT_VERIFIED = "certificate not verified (host is on the named allowlist in scripts/fetch_official.py)"

MAX_BYTES = 25 * 1024 * 1024
MAX_REDIRECTS = 5
MAX_AIA_HOPS = 3
TIMEOUT_S = 60
USER_AGENT = "scheme-text-fetcher/1.0 (reads public scheme pages)"
METHOD_HTML = "web page, converted to plain text (scripts/fetch_official.py)"
METHOD_PDF = "PDF text layer (pdftotext)"
METHOD_OCR = ("scanned PDF, read with local Tesseract OCR (eng+tam): may contain OCR errors, "
              "check the PDF before quoting")
SCAN_CHARS_PER_PAGE = 200  # fewer real characters than this per page = a scan


class FetchError(Exception):
    """The page could not be fetched safely. The message says why."""


def check_official(url: str) -> None:
    if not is_official_url(url):
        raise FetchError(f"refused: {url} is not an official *.gov.in address")


# ---------- certificates ----------

def tls_context() -> ssl.SSLContext:
    """Normal certificate checking (certifi roots), plus the extra intermediates we downloaded."""
    ctx = ssl.create_default_context(cafile=certifi.where())
    if EXTRA_CHAIN.exists():
        ctx.load_verify_locations(cafile=str(EXTRA_CHAIN))
    # An intermediate from our extra file may help build the chain, but must never end it: the chain has to
    # reach a real root. (Python 3.13+ turns partial chains on by default.)
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", 0)
    return ctx


def _openssl(*args: str, data: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["openssl", *args], input=data, capture_output=True, timeout=30)


def _server_certificate(host: str, port: int = 443) -> str:
    """The server's own certificate (PEM), read without checking it: we only use it to find its issuer."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((host, port), timeout=TIMEOUT_S) as sock, \
            ctx.wrap_socket(sock, server_hostname=host) as tls:
        return ssl.DER_cert_to_PEM_cert(tls.getpeercert(binary_form=True))


def _aia_url(cert_pem: str) -> str | None:
    """The "CA Issuers" address inside a certificate (where its issuer's certificate can be downloaded)."""
    out = _openssl("x509", "-noout", "-ext", "authorityInfoAccess", data=cert_pem.encode()).stdout.decode()
    m = re.search(r"CA Issuers - URI:(\S+)", out)
    return m.group(1) if m else None


def _download_certificate(url: str) -> str:
    if urlparse(url).scheme not in ("http", "https"):
        raise FetchError(f"odd AIA address {url!r}")
    r = httpx.get(url, timeout=TIMEOUT_S, follow_redirects=True, headers={"User-Agent": USER_AGENT})
    r.raise_for_status()
    if len(r.content) > 64 * 1024:
        raise FetchError(f"AIA certificate at {url} is too big")
    if r.content.lstrip().startswith(b"-----BEGIN CERTIFICATE-----"):
        return r.content.decode()
    return ssl.DER_cert_to_PEM_cert(r.content)


def _is_ca(cert_pem: str) -> bool:
    out = _openssl("x509", "-noout", "-ext", "basicConstraints", data=cert_pem.encode()).stdout.decode()
    return "CA:TRUE" in out


def _subject(cert_pem: str) -> str:
    return _openssl("x509", "-noout", "-subject", "-issuer", data=cert_pem.encode()).stdout.decode().strip()


def _chain_verifies(leaf_pem: str, intermediates: list[str]) -> bool:
    """openssl verify: does leaf -> intermediates reach a certifi root (a full chain, no shortcuts)?"""
    with tempfile.TemporaryDirectory() as tmp:
        leaf, chain = Path(tmp, "leaf.pem"), Path(tmp, "chain.pem")
        leaf.write_text(leaf_pem)
        chain.write_text("".join(intermediates))
        r = _openssl("verify", "-CAfile", certifi.where(), "-untrusted", str(chain), str(leaf))
        return r.returncode == 0 and r.stdout.decode().strip().endswith(": OK")


def fix_missing_intermediate(host: str) -> list[str]:
    """Download the intermediate certificate(s) a server forgot to send, via the AIA links.

    Saved to EXTRA_CHAIN only when `openssl verify` confirms the full chain reaches a trusted root.
    Returns the subjects added (empty if nothing was needed or nothing could be fixed).
    """
    leaf = _server_certificate(host)
    found: list[str] = []
    current = leaf
    for _ in range(MAX_AIA_HOPS):
        url = _aia_url(current)
        if not url:
            break
        cert = _download_certificate(url)
        if not _is_ca(cert):
            break
        found.append(cert)
        if _chain_verifies(leaf, found):
            existing = EXTRA_CHAIN.read_text() if EXTRA_CHAIN.exists() else ""
            new = [c for c in found if c.strip() not in existing]
            if new:
                EXTRA_CHAIN.parent.mkdir(exist_ok=True)
                with EXTRA_CHAIN.open("a") as f:
                    for c in new:
                        f.write(f"# for {host}, fetched {dt.date.today()} via AIA; checked with openssl verify\n")
                        f.write("# " + _subject(c).replace("\n", "\n# ") + "\n")
                        f.write(c.strip() + "\n")
            return [_subject(c).splitlines()[0] for c in new]
        current = cert
    return []


def _is_cert_error(e: Exception) -> bool:
    text = repr(e) + repr(getattr(e, "__cause__", ""))
    return "CERTIFICATE_VERIFY_FAILED" in text or "certificate verify failed" in text


# ---------- fetching ----------

@dataclass
class Fetched:
    url: str           # the address asked for (this is the source_url in the saved file)
    final_url: str     # after redirects (also *.gov.in)
    content: bytes
    content_type: str
    tls_verified: bool = True


def _get(url: str, verify, transport=None) -> Fetched:
    """Follow redirects by hand, so every hop can be checked."""
    current = url
    kw = {"transport": transport} if transport is not None else {"verify": verify}
    with httpx.Client(timeout=TIMEOUT_S, follow_redirects=False, headers={"User-Agent": USER_AGENT}, **kw) as client:
        for _ in range(MAX_REDIRECTS + 1):
            with client.stream("GET", current) as r:
                if r.is_redirect:
                    nxt = urljoin(current, r.headers.get("location", ""))
                    if not is_official_url(nxt):
                        raise FetchError(f"refused: {current} redirects to {nxt}, which is not *.gov.in")
                    current = nxt
                    continue
                if r.status_code != 200:
                    raise FetchError(f"{current}: HTTP {r.status_code}")
                body = b""
                for part in r.iter_bytes():
                    body += part
                    if len(body) > MAX_BYTES:
                        raise FetchError(f"{current}: bigger than {MAX_BYTES // (1024 * 1024)} MB")
                return Fetched(url, current, body, r.headers.get("content-type", ""))
    raise FetchError(f"{url}: too many redirects")


def fetch(url: str, transport=None) -> Fetched:
    """Download one official page or PDF. `transport` is for tests (no real network)."""
    check_official(url)
    try:
        return _get(url, tls_context(), transport)
    except httpx.ConnectError as e:
        if not _is_cert_error(e):
            raise FetchError(f"{url}: could not connect ({e})") from None
    host = urlparse(url).hostname or ""
    try:
        added = fix_missing_intermediate(host)
    except (OSError, FetchError, httpx.HTTPError, subprocess.SubprocessError) as e:
        added, why = [], str(e)
    else:
        why = "no AIA chain reached a trusted root"
    if added:
        print(f"  certificate fix for {host}: added {', '.join(added)} to {EXTRA_CHAIN.relative_to(ROOT)}")
        return _get(url, tls_context(), transport)
    if host in UNVERIFIED_TLS_HOSTS:
        print(f"  WARNING: {host}: {TLS_NOT_VERIFIED}")
        got = _get(url, False, transport)
        got.tls_verified = False
        return got
    raise FetchError(f"{url}: certificate can't be verified ({why}). Not fetched. If this official host is "
                     "known to be broken, add it to UNVERIFIED_TLS_HOSTS (the saved text is then marked)")


# ---------- turning it into text ----------

_SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form", "select", "button", "iframe",
         "head", "template"}
_BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article", "ul",
          "ol", "dl", "dt", "dd", "blockquote", "hr", "main", "aside", "caption"}
_CELL = {"td", "th"}


class _TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in _SKIP:
            self.skip += 1
        elif tag in _BLOCK:
            self.parts.append("\n")
        elif tag in _CELL:
            self.parts.append(" ")

    def handle_startendtag(self, tag, attrs):
        if tag in ("br", "hr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if not self.skip:
            self.parts.append(data)


def html_to_text(raw: bytes) -> tuple[str, str]:
    """(title, text): menus, scripts and forms removed; one line per paragraph / list item / table row."""
    p = _TextParser()
    p.feed(raw.decode("utf-8", errors="replace"))
    lines = [" ".join(line.split()) for line in html.unescape("".join(p.parts)).splitlines()]
    return " ".join(p.title.split()), "\n".join(line for line in lines if line)


def _pdftotext(path: Path) -> list[str]:
    r = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=300)
    if r.returncode != 0:
        raise FetchError(f"pdftotext failed: {r.stderr.decode(errors='replace')[:200]}")
    return r.stdout.decode("utf-8", errors="replace").split("\f")


def _ocr_pages(path: Path) -> list[str]:
    """Each page as a 300 dpi image -> local Tesseract (eng+tam). Nothing leaves the machine."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", "300", "-png", str(path), str(Path(tmp, "page"))], check=True,
                       capture_output=True, timeout=600)
        pages = []
        for img in sorted(Path(tmp).glob("page*.png")):
            r = subprocess.run(["tesseract", str(img), "-", "-l", "eng+tam"], capture_output=True, timeout=300)
            pages.append(r.stdout.decode("utf-8", errors="replace"))
        return pages


def is_scan(pages: list[str]) -> bool:
    real = [p for p in pages if p.strip()] or [""]
    chars = sum(len("".join(p.split())) for p in pages)
    return chars / max(len(real), 1) < SCAN_CHARS_PER_PAGE


def pdf_to_text(raw: bytes) -> tuple[str, str]:
    """(method, text). The text layer if there is one; OCR only for a scan."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp, "doc.pdf")
        path.write_bytes(raw)
        pages = _pdftotext(path)
        method = METHOD_PDF
        if is_scan(pages):
            pages, method = _ocr_pages(path), METHOD_OCR
    clean = ["\n".join(" ".join(line.split()) for line in p.splitlines() if line.strip()) for p in pages]
    return method, f"\n{PAGE_BREAK}\n".join(p for p in clean if p)


def to_text(got: Fetched) -> tuple[str, str, str]:
    """(title, method, text)."""
    if got.content.lstrip()[:5] == b"%PDF-":
        method, text = pdf_to_text(got.content)
        name = Path(urlparse(got.url).path).name
        return name, method, text
    if "html" in got.content_type or got.content.lstrip()[:1] == b"<":
        title, text = html_to_text(got.content)
        return title, METHOD_HTML, text
    if got.content_type.startswith("text/"):
        return "", "plain text file", got.content.decode("utf-8", errors="replace").strip()
    raise FetchError(f"{got.url}: not a web page or PDF ({got.content_type or 'unknown type'})")


# ---------- saving ----------

def _slug(url: str) -> str:
    u = urlparse(url)
    return re.sub(r"[^a-z0-9]+", "_", f"{u.hostname}{u.path}".lower()).strip("_")[:70]


def _saved_files(folder: Path) -> dict[str, Path]:
    out = {}
    for p in sorted(folder.glob("*.txt")):
        try:
            out[parse_source(p.read_text(encoding="utf-8")).source_url] = p
        except ValueError:
            continue
    return out


def _add_scheme_to_header(path: Path, scheme_id: str) -> None:
    head, sep, body = path.read_text(encoding="utf-8").partition("\n---\n")
    lines = head.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("schemes:"):
            ids = [s.strip() for s in line.split(":", 1)[1].split(",") if s.strip()]
            if scheme_id not in ids:
                lines[i] = "schemes: " + ", ".join([*ids, scheme_id])
    path.write_text("\n".join(lines) + sep + body, encoding="utf-8")


def save(url: str, scheme_id: str, folder: Path = SOURCES_DIR, transport=None, today: dt.date | None = None) -> Path:
    """Fetch url and save its text. If this URL is already saved, keep that text (so existing quotes stay valid)
    and just add scheme_id to its `schemes:` line."""
    check_official(url)
    existing = _saved_files(folder).get(url)
    if existing is not None:
        _add_scheme_to_header(existing, scheme_id)
        print(f"  already saved: {existing.name} (reused; added {scheme_id} to its schemes)")
        return existing
    got = fetch(url, transport)
    title, method, text = to_text(got)
    if len(text) < 300:
        print(f"  WARNING: {url} gave only {len(text)} characters of text (a JavaScript page?)")
    header = [f"source_url: {url}"]
    if got.final_url != url:
        header.append(f"final_url: {got.final_url}")
    header += [f"fetched_on: {today or dt.date.today()}", f"title: {title or _slug(url)}",
               f"schemes: {scheme_id}", f"method: {method}"]
    if not got.tls_verified:
        header.append(f"tls: {TLS_NOT_VERIFIED}")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{scheme_id}__{_slug(url)}.txt"
    n = 2
    while path.exists():
        path = folder / f"{scheme_id}__{_slug(url)}_{n}.txt"
        n += 1
    path.write_text("\n".join(header) + "\n---\n" + text + "\n", encoding="utf-8")
    print(f"  saved {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path} ({method})")
    return path
