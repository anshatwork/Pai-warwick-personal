"""Accounts, roles and sign-in (email one-time code or Google).

Rules (docs/ROLES_LOGIN_DEALS.md):
  * Roles are ordered customer < staff < manager; ``has_role`` compares ranks.
  * A one-time code is 6 random digits from ``secrets`` (never
    ``random``, which is predictable), stored only as a salted SHA-256 hash, valid for 10 minutes,
    with at most 5 wrong guesses. A new request replaces the old code.
  * A session token is 32 random bytes; only its SHA-256 hash is stored, so a
    copy of the database cannot be used to sign in.
  * The verified email is the identity: the emailed code and Google sign-in
    with the same address reach the same account.
  * Signing in with an unknown email creates a customer with no member number.
    They then choose once: claim an existing member number that nobody else
    holds, or be added to the member directory with a new one. Staff and
    managers are only created by a manager, or by BASKET_MANAGER_EMAILS.

Time and space: every operation is a constant number of indexed lookups,
O(log n) in the number of users / sessions (SQLite B-tree indexes).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .mailer import Mailer
from .repository import RecordConflictError, RecordNotFoundError, UserRepository

ROLES = ("customer", "staff", "manager")
_RANK = {role: rank for rank, role in enumerate(ROLES)}
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

CODE_TTL = timedelta(minutes=10)
CODE_RESEND_GAP = timedelta(seconds=30)
MAX_CODE_ATTEMPTS = 5


class AuthError(Exception):
    """Sign-in failed. The message is safe to show the user."""


class RateLimitedError(AuthError):
    pass


class NoAccountError(AuthError):
    """Signing in (not up) with an email that has no account."""


def has_role(user_role: str, needed: str) -> bool:
    return _RANK[user_role] >= _RANK[needed]


def normalise_email(email: str) -> str:
    email = (email or "").strip().lower()
    if len(email) > 254 or not _EMAIL.match(email):
        raise ValueError("Enter a valid email address")
    return email


def synthetic_email(member_id: int) -> str:
    """Placeholder address for a dataset member. example.com is reserved
    (RFC 2606), so nothing sent to it reaches a real person."""
    return f"member{int(member_id)}@example.com"


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S")


@dataclass(frozen=True)
class Session:
    token: str        # give to the client once; only its hash is stored
    user: dict
    expires_at: str


class AuthService:
    def __init__(self, users: UserRepository, mailer: Mailer, session_days: int = 7,
                 manager_emails: Iterable[str] = (), clock: Callable[[], datetime] | None = None) -> None:
        self.users = users
        self.mailer = mailer
        self.session_ttl = timedelta(days=session_days)
        self.manager_emails = {e.strip().lower() for e in manager_emails if e.strip()}
        self.clock = clock or (lambda: datetime.now(UTC))

    def now(self) -> str:
        return _stamp(self.clock())

    # ---- email one-time code ---------------------------------------------
    def request_code(self, email: str) -> None:
        """Send a code to ``email``. Works the same for known and unknown
        addresses, so the response never reveals whether an account exists."""
        email = normalise_email(email)
        user = self.users.find_user_by_email(email)
        if user is not None and not user["active"]:
            return  # silently: a disabled account gets no code, and the caller cannot tell
        existing = self.users.get_otp(email)
        now = self.clock()
        if existing and existing["sent_at"] > _stamp(now - CODE_RESEND_GAP):
            raise RateLimitedError("A code was sent less than 30 seconds ago. Wait a moment and try again.")
        code = f"{secrets.randbelow(10**6):06d}"
        salt = secrets.token_hex(16)
        self.users.put_otp(email, salt, _hash(salt + code), _stamp(now), _stamp(now + CODE_TTL))
        self.mailer.send(email, "Your Basket sign-in code",
                         f"Your sign-in code is {code}. It expires in 10 minutes.\n"
                         "If you did not ask for it, ignore this email.")

    def verify_code(self, email: str, code: str, create: bool = False) -> Session:
        email = normalise_email(email)
        stored = self.users.get_otp(email)
        wrong = AuthError("That code is wrong or has expired. Ask for a new one.")
        if stored is None or stored["expires_at"] <= self.now() or stored["attempts"] >= MAX_CODE_ATTEMPTS:
            raise wrong
        if not hmac.compare_digest(stored["code_hash"], _hash(stored["salt"] + (code or "").strip())):
            self.users.count_otp_attempt(email)
            raise wrong
        self._check_can_sign_in(email, create)  # before using the code up, so it still works for sign-up
        self.users.delete_otp(email)  # a code works once
        return self._sign_in(email, create=create)

    # ---- Google -------------------------------------------------------------
    def sign_in_with_google(self, claims: dict, create: bool = False) -> Session:
        """``claims`` come from a Google ID token already checked by
        ``google.verify_id_token`` (signature, audience, expiry)."""
        if str(claims.get("email_verified")).lower() != "true":
            raise AuthError("Google has not verified this email address")
        return self._sign_in(normalise_email(claims.get("email", "")), claims.get("name"), create)

    # ---- sessions -------------------------------------------------------------
    def _check_can_sign_in(self, email: str, create: bool) -> None:
        if not create and email not in self.manager_emails and self.users.find_user_by_email(email) is None:
            raise NoAccountError("There is no account for this email yet. Sign up first.")

    def _sign_in(self, email: str, name: str | None = None, create: bool = False) -> Session:
        """The one path every sign-in method ends in, so the role check is the
        same for codes, Google and the CLI: the role stored on the account, or
        manager for a BASKET_MANAGER_EMAILS address. ``create`` is True for
        sign-up; signing up with an existing account just signs in."""
        self._check_can_sign_in(email, create)
        user = self.users.find_user_by_email(email)
        if user is None:
            role = "manager" if email in self.manager_emails else "customer"
            user_id = self.users.create_user(email, role, self.now(), display_name=name)
            user = self.users.get_user(user_id)
        elif user["role"] != "manager" and email in self.manager_emails:
            self.users.update_user(user["user_id"], role="manager")
            user = self.users.get_user(user["user_id"])
        if not user["active"]:
            raise AuthError("This account has been disabled. Ask a manager.")
        token = secrets.token_urlsafe(32)
        expires = _stamp(self.clock() + self.session_ttl)
        self.users.create_session(_hash(token), user["user_id"], self.now(), expires)
        self.users.add_audit(self.now(), user["user_id"], "SIGN_IN", email)
        return Session(token, user, expires)

    def user_for_token(self, token: str) -> dict | None:
        return self.users.session_user(_hash(token), self.now()) if token else None

    def sign_out(self, token: str) -> None:
        self.users.delete_session(_hash(token))

    # ---- demo sign-in (BASKET_MOCK_LOGIN=1 only) ----------------------------
    MOCK_STAFF_EMAILS = {"manager": "mock-manager@example.com", "staff": "mock-staff@example.com"}

    def mock_sign_in(self, role: str, member_id: int | None = None) -> Session:
        """Sign in as a demo manager or staff member, or as the customer for
        any existing member number, with no email. Only for a local demo:
        the API refuses it unless BASKET_MOCK_LOGIN=1."""
        if role in self.MOCK_STAFF_EMAILS:
            email = self.MOCK_STAFF_EMAILS[role]
            user = self.users.find_user_by_email(email)
            if user is None:
                self.add_user(email, role, display_name=f"Demo {role}")
            elif user["role"] != role:
                self.users.update_user(user["user_id"], role=role)
        elif role == "customer":
            if member_id is None:
                raise ValueError("Pick a member number")
            if not self.users.member_exists(member_id):
                raise RecordNotFoundError(f"There is no member {member_id}")
            user = self.users.find_user_by_member(member_id)
            if user is None:
                self.add_user(synthetic_email(member_id), "customer", member_id=member_id)
                user = self.users.find_user_by_member(member_id)
            email = user["email"]
        else:
            raise ValueError(f"role must be one of {', '.join(ROLES)}")
        session = self._sign_in(email)
        self.users.add_audit(self.now(), session.user["user_id"], "MOCK_SIGN_IN", f"role={role} member={member_id}")
        return session

    def issue_session(self, email: str) -> Session:
        """For the CLI only: a session for an existing account, no code needed
        (whoever can run the CLI can already edit the database file)."""
        email = normalise_email(email)
        if self.users.find_user_by_email(email) is None:
            raise RecordNotFoundError(f"No account for {email}")
        return self._sign_in(email)

    # ---- choosing a member number (customer, once) ---------------------------
    def choose_member(self, user: dict, member_id: int | None = None, replace: bool = False) -> dict:
        """Claim ``member_id``, or with None add a new member to the directory.

        Nothing proves a shopper owns an existing number (the data has no
        emails), so a claim is only for a number with no real account behind
        it, and is audited; a manager can unlink it. Every sign-up shows the
        choice again, so an account that has a number may switch with
        ``replace`` (a demo convenience; a real shop would ask for proof).
        """
        if user["role"] != "customer":
            raise RecordConflictError("Only customer accounts have a member number")
        current = user["member_id"]
        if current is not None and not replace:
            raise RecordConflictError("This account already has a member number")
        if current is not None and member_id == current:
            return user  # "keep my number"
        new = member_id is None
        if new:
            member_id = self.users.next_member_id()
        elif not self.users.member_exists(member_id):
            raise RecordNotFoundError(f"There is no member {member_id}")
        self.users.link_member(user["user_id"], member_id, synthetic_email(member_id), replace=current is not None)
        self.users.add_member(member_id)
        action = "CHANGE_MEMBER" if current is not None else "NEW_MEMBER" if new else "CLAIM_MEMBER"
        self.users.add_audit(self.now(), user["user_id"], action,
                             f"member={member_id}" + (f" (was {current})" if current is not None else ""))
        return self.users.get_user(user["user_id"])

    # ---- account management (manager) ---------------------------------------
    def add_user(self, email: str, role: str, by: int | None = None, member_id: int | None = None,
                 display_name: str | None = None) -> dict:
        if role not in _RANK:
            raise ValueError(f"role must be one of {', '.join(ROLES)}")
        if role == "customer" and member_id is None:
            member_id = self.users.next_member_id()
        user_id = self.users.create_user(normalise_email(email), role, self.now(), member_id=member_id,
                                         display_name=display_name, created_by=by)
        self.users.add_audit(self.now(), by, "ADD_USER", f"{email} role={role}")
        return self.users.get_user(user_id)

    def update_user(self, user_id: int, by: int, **changes) -> dict:
        if user_id == by and (changes.get("role", "manager") != "manager" or changes.get("active", True) is False):
            raise RecordConflictError("You cannot demote or disable your own account")
        if "email" in changes and changes["email"] is not None:
            changes["email"] = normalise_email(changes["email"])
        if "role" in changes and changes["role"] not in _RANK:
            raise ValueError(f"role must be one of {', '.join(ROLES)}")
        if "active" in changes and changes["active"] is not None:
            changes["active"] = int(bool(changes["active"]))
        # None means "leave as it is", except member_id, where an explicit None unlinks.
        changes = {k: v for k, v in changes.items() if v is not None or k == "member_id"}
        self.users.update_user(user_id, **changes)
        if changes.get("active") == 0:
            self.users.delete_sessions_for(user_id)  # disabling signs them out everywhere
        self.users.add_audit(self.now(), by, "UPDATE_USER", f"user_id={user_id} {changes}")
        return self.users.get_user(user_id)

    def seed_customers(self) -> int:
        """Give every dataset member without an account a synthetic email."""
        rows = [(synthetic_email(m), m) for m in self.users.members_without_account()]
        return self.users.create_customers(rows, self.now()) if rows else 0

    def audit(self, user_id: int | None, action: str, detail: str = "") -> None:
        self.users.add_audit(self.now(), user_id, action, detail)
