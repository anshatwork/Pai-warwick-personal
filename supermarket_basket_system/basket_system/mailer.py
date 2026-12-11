"""Sending sign-in codes by email.

Two implementations share one method, ``send(to, subject, body)``:

* ``SmtpMailer`` uses the standard-library ``smtplib`` with STARTTLS.
* ``ConsoleMailer`` prints the message to the server's terminal (stderr)
  instead. It is used when no SMTP host is configured, so the app can be run
  and tested on a laptop with no mail server. It must never be the mailer of a
  real deployment, because anyone who can read the output can read the codes.
  It has its own logger on purpose: creating an ActivityLogger without a file
  would install a do-nothing handler on the shared activity logger and silence
  the activity log for the rest of the process.

Settings come from environment variables, not config.ini, because they hold a
password that must not be committed:

    BASKET_SMTP_HOST, BASKET_SMTP_PORT (default 587), BASKET_SMTP_USER,
    BASKET_SMTP_PASSWORD, BASKET_SMTP_FROM
"""

from __future__ import annotations

import logging
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from typing import Protocol


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


_console = logging.getLogger("basket_system.console_mailer")


class ConsoleMailer:
    def __init__(self) -> None:
        if not _console.handlers:
            handler = logging.StreamHandler(sys.stderr)
            handler.setFormatter(logging.Formatter("%(asctime)s | MAIL    | %(message)s"))
            _console.addHandler(handler)
            _console.setLevel(logging.INFO)
            _console.propagate = False
        self.sent: list[tuple[str, str, str]] = []  # kept so tests can read the code

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))
        _console.info("(no SMTP configured) to=%s subject=%r body=%r", to, subject, body)


class SmtpMailer:
    def __init__(self, host: str, port: int, user: str | None, password: str | None, sender: str) -> None:
        self.host, self.port, self.user, self.password, self.sender = host, port, user, password, sender

    def send(self, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = self.sender, to, subject
        message.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if self.user:
                smtp.login(self.user, self.password or "")
            smtp.send_message(message)


def mailer_from_env() -> Mailer:
    host = os.environ.get("BASKET_SMTP_HOST", "").strip()
    if not host:
        return ConsoleMailer()
    user = os.environ.get("BASKET_SMTP_USER") or None
    return SmtpMailer(host, int(os.environ.get("BASKET_SMTP_PORT", "587")), user,
                      os.environ.get("BASKET_SMTP_PASSWORD"),
                      os.environ.get("BASKET_SMTP_FROM") or user or "no-reply@localhost")
