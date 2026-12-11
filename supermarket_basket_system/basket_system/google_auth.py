"""Checking a Google ID token (from Google Identity Services in the browser).

Google's ``tokeninfo`` endpoint checks the token's signature and expiry and
returns its claims. We then check that the token was issued for *our* client
id (``aud``), by Google (``iss``), and is not expired. Calling the endpoint is
simpler to explain than verifying the JWT signature ourselves against Google's
rotating public keys; the cost is one HTTPS request per sign-in, which is fine
at this scale. Google documents both options.
"""

from __future__ import annotations

import time

import httpx

from .auth import AuthError

TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


def check_claims(claims: dict, client_id: str, now: float | None = None) -> dict:
    """Pure checks on already-decoded claims (unit-tested without the network)."""
    if claims.get("aud") != client_id:
        raise AuthError("This Google sign-in was not made for this app")
    if claims.get("iss") not in ISSUERS:
        raise AuthError("This sign-in did not come from Google")
    if int(claims.get("exp", 0)) <= (now if now is not None else time.time()):
        raise AuthError("The Google sign-in has expired. Try again.")
    return claims


def verify_id_token(id_token: str, client_id: str) -> dict:
    try:
        response = httpx.get(TOKENINFO_URL, params={"id_token": id_token}, timeout=10)
    except httpx.HTTPError as exc:
        raise AuthError("Could not reach Google to check the sign-in. Try again.") from exc
    if response.status_code != 200:
        raise AuthError("Google did not accept this sign-in")
    return check_claims(response.json(), client_id)
