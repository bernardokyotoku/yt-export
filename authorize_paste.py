#!/usr/bin/env python3
"""
authorize_paste.py — OAuth for yt_export when your browser can't reach this box.

    .venv/bin/python authorize_paste.py start
        Prints a consent URL. Open it on ANY device (laptop, phone), pick the
        Google account, allow. The browser then lands on http://localhost:8095/
        which will NOT load — that's expected. Copy the FULL address-bar URL.

    .venv/bin/python authorize_paste.py finish '<pasted address-bar URL>'
        Exchanges the code (this box -> Google directly) and saves token.json.

Nothing sensitive travels through whatever browser you use: the one-time
code in the pasted URL expires within ~10 minutes and is consumed on the
spot. The refresh token is written only on this machine.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from google_auth_oauthlib.flow import Flow

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]
PORT = 8095
STATE_FILE = ".auth_state.json"


def redirect_uri():
    return f"http://localhost:{PORT}/"


def cmd_start(args):
    secrets_path = Path(args.client_secrets)
    if not secrets_path.exists():
        sys.exit(f"error: {secrets_path} not found — do the README.md setup first.")
    cfg = json.loads(secrets_path.read_text(encoding="utf-8"))
    if "web" in cfg:
        print(f"NOTE: this is a WEB-application client. For this flow,")
        print(f"      {redirect_uri()} must be listed under 'Authorized redirect")
        print("      URIs' for this client in the Google Cloud console (exact match),")
        print("      otherwise Google shows redirect_uri_mismatch after consent.")
        print(f"      Registered now: {cfg['web'].get('redirect_uris', [])}")
        print()
    flow = Flow.from_client_secrets_file(str(secrets_path), SCOPES,
                                         redirect_uri=redirect_uri())
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url, state = flow.authorization_url(
        access_type="offline", prompt="consent",
        code_verifier=verifier, code_challenge=challenge,
        code_challenge_method="S256")
    Path(STATE_FILE).write_text(json.dumps({
        "verifier": verifier,
        "state": state,
        "client_secrets": str(secrets_path.resolve()),
    }))
    print("STEP 1 — open this URL in any browser, on any device:")
    print()
    print(url)
    print()
    print("If Google warns the app is unverified: Advanced -> Go to yt-export.")
    print(f"STEP 2 — after allowing, the browser lands on http://localhost:{PORT}/…")
    print("          and the page will not load. That is expected.")
    print("STEP 3 — copy the FULL URL from the address bar, then run here:")
    print(f"          .venv/bin/python authorize_paste.py finish '<pasted URL>'")


def cmd_finish(args):
    try:
        st = json.loads(Path(STATE_FILE).read_text())
    except FileNotFoundError:
        sys.exit("error: no pending authorization — run 'start' first.")
    q = parse_qs(urlparse(args.url).query)
    if q.get("state", [None])[0] != st["state"]:
        sys.exit("error: state mismatch — run 'start' again and use the fresh URL.")
    code = q.get("code", [None])[0]
    if not code:
        sys.exit("error: no ?code= in that URL — copy the whole address, "
                 "including the query string after the '?'.")
    flow = Flow.from_client_secrets_file(st["client_secrets"], SCOPES,
                                         redirect_uri=redirect_uri())
    try:
        flow.fetch_token(code=code, code_verifier=st["verifier"])
    except Exception as e:
        sys.exit(f"error: Google rejected the code (expired or already used: {e}).\n"
                 "Run 'start' again for a fresh URL.")
    Path(args.token).write_text(flow.credentials.to_json())
    Path(STATE_FILE).unlink(missing_ok=True)
    print(f"Authorization saved to {args.token} — you're done. Export with:")
    print("  .venv/bin/python yt_export.py")


def main():
    p = argparse.ArgumentParser(
        description="Headless-friendly OAuth for yt_export: consent on any "
                    "device, paste the redirect URL back here.")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("start", help="print the consent URL")
    ps.add_argument("--client-secrets", default="client_secret.json")
    ps.add_argument("--token", default="token.json")
    ps.set_defaults(func=cmd_start)

    pf = sub.add_parser("finish", help="complete the exchange from the pasted URL")
    pf.add_argument("url", help="full http://localhost:8095/... URL from the address bar")
    pf.add_argument("--client-secrets", default="client_secret.json")
    pf.add_argument("--token", default="token.json")
    pf.set_defaults(func=cmd_finish)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
