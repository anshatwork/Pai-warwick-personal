"""AuthService rules: codes, sessions, roles, sign-up. A fake clock makes
expiry testable without waiting."""

import re
from datetime import UTC, datetime, timedelta

import pytest

from basket_system.auth import AuthError, AuthService, NoAccountError, RateLimitedError, has_role, synthetic_email
from basket_system.database import DatabaseManager
from basket_system.google_auth import check_claims
from basket_system.mailer import ConsoleMailer
from basket_system.repository import RecordConflictError, RecordNotFoundError, UserRepository
from tests.conftest import ROOT


class Clock:
    def __init__(self) -> None:
        self.at = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.at

    def advance(self, **delta) -> None:
        self.at += timedelta(**delta)


@pytest.fixture
def setup():
    db = DatabaseManager(":memory:", ROOT / "sql" / "schema.sql")
    db.create_schema()
    clock, mailer = Clock(), ConsoleMailer()
    auth = AuthService(UserRepository(db), mailer, manager_emails=["boss@shop.test"], clock=clock)
    yield auth, mailer, clock
    db.close()


def last_code(mailer: ConsoleMailer) -> str:
    return re.search(r"\b(\d{6})\b", mailer.sent[-1][2]).group(1)


def test_role_order():
    assert has_role("manager", "staff") and has_role("staff", "staff")
    assert not has_role("customer", "staff") and not has_role("staff", "manager")


def test_code_signs_in_once_and_unknown_email_becomes_customer(setup):
    auth, mailer, _ = setup
    auth.request_code("  New.Shopper@Mail.test ")
    with pytest.raises(NoAccountError):                       # signing *in* needs an account
        auth.verify_code("new.shopper@mail.test", last_code(mailer))
    session = auth.verify_code("new.shopper@mail.test", last_code(mailer), create=True)  # signing up
    assert session.user["role"] == "customer" and session.user["member_id"] is None  # chosen next
    assert auth.user_for_token(session.token)["email"] == "new.shopper@mail.test"
    with pytest.raises(AuthError):  # a code works only once
        auth.verify_code("new.shopper@mail.test", last_code(mailer))


def test_code_is_stored_hashed(setup):
    auth, mailer, _ = setup
    auth.request_code("a@b.test")
    stored = auth.users.get_otp("a@b.test")
    assert last_code(mailer) not in stored["code_hash"] and len(stored["code_hash"]) == 64


def test_code_expires_after_ten_minutes(setup):
    auth, mailer, clock = setup
    auth.request_code("a@b.test")
    clock.advance(minutes=10, seconds=1)
    with pytest.raises(AuthError):
        auth.verify_code("a@b.test", last_code(mailer))


def test_five_wrong_guesses_lock_the_code(setup):
    auth, mailer, _ = setup
    auth.request_code("a@b.test")
    right = last_code(mailer)
    wrong = f"{(int(right) + 1) % 10**6:06d}"
    for _ in range(5):
        with pytest.raises(AuthError):
            auth.verify_code("a@b.test", wrong)
    with pytest.raises(AuthError):  # even the right code is refused now
        auth.verify_code("a@b.test", right)


def test_resend_is_rate_limited_and_replaces_the_old_code(setup):
    auth, mailer, clock = setup
    auth.request_code("a@b.test")
    first = last_code(mailer)
    with pytest.raises(RateLimitedError):
        auth.request_code("a@b.test")
    clock.advance(seconds=31)
    auth.request_code("a@b.test")
    if last_code(mailer) != first:  # 1 in a million they match by chance
        with pytest.raises(AuthError):
            auth.verify_code("a@b.test", first)


def test_session_expires(setup):
    auth, mailer, clock = setup
    auth.request_code("a@b.test")
    token = auth.verify_code("a@b.test", last_code(mailer), create=True).token
    clock.advance(days=7, seconds=1)
    assert auth.user_for_token(token) is None


def test_bootstrap_email_becomes_manager_without_member(setup):
    auth, mailer, _ = setup
    auth.request_code("boss@shop.test")
    user = auth.verify_code("boss@shop.test", last_code(mailer)).user
    assert user["role"] == "manager" and user["member_id"] is None


def test_disabling_a_user_ends_their_sessions_and_blocks_codes(setup):
    auth, mailer, _ = setup
    boss = auth.add_user("boss2@shop.test", "manager")
    staff = auth.add_user("till@shop.test", "staff", by=boss["user_id"])
    token = auth.issue_session("till@shop.test").token
    auth.update_user(staff["user_id"], by=boss["user_id"], active=False)
    assert auth.user_for_token(token) is None
    sent = len(mailer.sent)
    auth.request_code("till@shop.test")
    assert len(mailer.sent) == sent  # no code, but no error either (no account discovery)


def test_manager_cannot_demote_self_and_emails_are_unique(setup):
    auth, _, _ = setup
    boss = auth.add_user("boss2@shop.test", "manager")
    with pytest.raises(RecordConflictError):
        auth.update_user(boss["user_id"], by=boss["user_id"], role="staff")
    with pytest.raises(RecordConflictError):
        auth.add_user("BOSS2@shop.test", "staff")


def test_seed_customers_gives_each_member_a_reserved_address(app):
    auth = AuthService(UserRepository(app.db), ConsoleMailer())
    assert auth.seed_customers() == 3          # members 1, 2, 3 in the tiny dataset
    assert auth.seed_customers() == 0          # running again adds nothing
    assert auth.users.find_user_by_member(2)["email"] == synthetic_email(2) == "member2@example.com"
    assert auth.users.next_member_id() == 4


def test_google_claims_checks():
    good = {"aud": "cid", "iss": "https://accounts.google.com", "exp": "2000", "email": "a@b.test"}
    assert check_claims(good, "cid", now=1000) == good
    for bad in ({**good, "aud": "other"}, {**good, "iss": "evil.test"}, {**good, "exp": "999"}):
        with pytest.raises(AuthError):
            check_claims(bad, "cid", now=1000)


def test_google_needs_a_verified_email(setup):
    auth, _, _ = setup
    with pytest.raises(AuthError):
        auth.sign_in_with_google({"email": "a@b.test", "email_verified": "false"})
    claims = {"email": "a@b.test", "email_verified": "true"}
    assert auth.sign_in_with_google(claims, create=True).user["role"] == "customer"


def test_console_mailer_does_not_silence_the_activity_log(tmp_path):
    """Regression: the first mailer used to create an ActivityLogger with no file,
    which put a do-nothing handler on the shared logger before the API's own
    logger (with a file) was made, so nothing was written to activity.log."""
    import logging
    shared = logging.getLogger("basket_system")
    saved = shared.handlers[:]
    shared.handlers.clear()
    try:
        ConsoleMailer().send("a@b.test", "s", "b")
        from basket_system.activity_logger import ActivityLogger
        log_file = tmp_path / "activity.log"
        ActivityLogger(log_file).info("after the mailer")
        for handler in shared.handlers:
            handler.flush()
        assert "after the mailer" in log_file.read_text()
    finally:
        for handler in shared.handlers:
            handler.close()
        shared.handlers[:] = saved


def new_shopper(auth, email: str) -> dict:
    return auth.sign_in_with_google({"email": email, "email_verified": "true"}, create=True).user


def test_claiming_a_member_replaces_its_placeholder_once(app):
    auth = AuthService(UserRepository(app.db), ConsoleMailer())
    auth.seed_customers()
    first, second = new_shopper(auth, "one@mail.test"), new_shopper(auth, "two@mail.test")
    assert auth.choose_member(first, 2)["member_id"] == 2
    assert auth.users.find_user_by_email(synthetic_email(2)) is None
    with pytest.raises(RecordConflictError):                      # taken by a real account
        auth.choose_member(second, 2)
    with pytest.raises(RecordNotFoundError):
        auth.choose_member(second, 999)
    with pytest.raises(RecordConflictError):                      # only one choice
        auth.choose_member(auth.users.get_user(first["user_id"]), 1)
    assert auth.users.find_user_by_member(1) is not None          # failed claims changed nothing


def test_new_member_joins_the_directory_and_survives_reimport(app):
    auth = AuthService(UserRepository(app.db), ConsoleMailer())
    before = app.repo.counts()["unique_members"]
    user = auth.choose_member(new_shopper(auth, "new@mail.test"))
    assert user["member_id"] == 4 and app.repo.counts()["unique_members"] == before + 1
    app.import_csv()
    assert auth.users.member_exists(4)


def test_manager_can_unlink_a_member(app):
    auth = AuthService(UserRepository(app.db), ConsoleMailer())
    boss = auth.add_user("boss@shop.test", "manager")
    user = auth.choose_member(new_shopper(auth, "one@mail.test"), 1)
    assert auth.update_user(user["user_id"], by=boss["user_id"], member_id=None)["member_id"] is None
    assert auth.update_user(user["user_id"], by=boss["user_id"], display_name="A")["member_id"] is None



def test_code_and_google_give_the_same_account_and_role(setup):
    """Both methods end in one sign-in path, so the role comes from the account."""
    auth, mailer, clock = setup
    staff = auth.add_user("till@shop.test", "staff")
    auth.request_code("till@shop.test")
    by_code = auth.verify_code("till@shop.test", last_code(mailer)).user
    by_google = auth.sign_in_with_google({"email": "Till@Shop.test", "email_verified": "true"}).user
    assert by_code["user_id"] == by_google["user_id"] == staff["user_id"] and by_google["role"] == "staff"
    boss = auth.sign_in_with_google({"email": "boss@shop.test", "email_verified": "true"}).user
    assert boss["role"] == "manager"                                  # bootstrap list, no sign-up needed


def test_signing_in_again_keeps_the_member_choice(app):
    auth = AuthService(UserRepository(app.db), ConsoleMailer())
    first = auth.choose_member(new_shopper(auth, "back@mail.test"), 2)
    again = auth.sign_in_with_google({"email": "back@mail.test", "email_verified": "true"}).user
    assert again["user_id"] == first["user_id"] and again["member_id"] == 2   # not asked again
    signup_again = auth.sign_in_with_google({"email": "back@mail.test", "email_verified": "true"}, create=True).user
    assert signup_again["member_id"] == 2                             # sign-up with an account just signs in


def test_mock_sign_in_for_each_role(app):
    auth = AuthService(UserRepository(app.db), ConsoleMailer())
    assert auth.mock_sign_in("manager").user["role"] == "manager"
    assert auth.mock_sign_in("staff").user["role"] == "staff"
    customer = auth.mock_sign_in("customer", 3).user
    assert customer["role"] == "customer" and customer["member_id"] == 3
    assert auth.mock_sign_in("customer", 3).user["user_id"] == customer["user_id"]   # same account next time
    with pytest.raises(RecordNotFoundError):
        auth.mock_sign_in("customer", 999)
    with pytest.raises(ValueError):
        auth.mock_sign_in("customer")


def test_switching_member_number_on_sign_up(app):
    auth = AuthService(UserRepository(app.db), ConsoleMailer())
    other = auth.choose_member(new_shopper(auth, "other@mail.test"), 2)
    user = auth.choose_member(new_shopper(auth, "me@mail.test"), 1)
    assert auth.choose_member(user, 1, replace=True)["member_id"] == 1            # keep: no change
    with pytest.raises(RecordConflictError):                                   # taken by a real account
        auth.choose_member(user, other["member_id"], replace=True)
    assert auth.users.get_user(user["user_id"])["member_id"] == 1              # rolled back, still 1
    assert auth.choose_member(user, 3, replace=True)["member_id"] == 3
    new = auth.choose_member(auth.users.get_user(user["user_id"]), None, replace=True)
    assert new["member_id"] == 4                                               # a fresh number
    assert auth.users.audit_entries(1)[0]["action"] == "CHANGE_MEMBER"
