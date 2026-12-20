"""Password recovery for a self-hosted deployment (§21, §23.1).

There is no mail server here, so "forgot my password" has no email link to
send. The honest answer for an install that runs on someone's own host is a
command the operator runs there:

    python -m app.core.passwords reset you@example.com

It reads the new password from the terminal (never from an argument, which
lands in shell history and `ps`), refuses anything the API would refuse,
rewrites the hash, and **revokes that account's sessions** — a reset that
leaves the stolen token working is not a reset.

The login throttle's remedy pointed at "a password reset" before this module
existed; `core/ratelimit.py` now names the command instead.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select

from .db import SessionLocal
from .security import hash_password

MIN_LENGTH = 8


def reset(email: str, password: str) -> dict[str, object]:
    """Rewrite one account's password and revoke its live sessions."""
    from ..models.identity import AuthSession, User, utcnow

    if len(password) < MIN_LENGTH:
        raise ValueError(f"a password needs at least {MIN_LENGTH} characters")

    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.email == email)).first()
        if user is None:
            raise LookupError(f"no account with the email {email}")

        user.hashed_password = hash_password(password)
        now = utcnow()
        sessions = db.scalars(select(AuthSession)
                              .where(AuthSession.user_id == user.id,
                                     AuthSession.revoked_at.is_(None))).all()
        for row in sessions:
            row.revoked_at = now
        db.commit()

        try:
            from ..engines.relay.audit import AuditChain

            AuditChain(db).append("auth", {
                "event": "password_reset", "user_id": user.id,
                "sessions_revoked": len(sessions),
            })
            db.commit()
        except Exception:      # the audit chain is never worth losing the reset
            db.rollback()

        return {"email": user.email, "sessions_revoked": len(sessions)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.core.passwords")
    parser.add_argument("email", help="the account to reset")
    parser.add_argument("--stdin", action="store_true",
                        help="read the password from a pipe instead of the terminal")
    args = parser.parse_args(argv)

    if args.stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("new password: ")
        again = getpass.getpass("again: ")
        if password != again:
            print("the two passwords do not match — nothing was changed", file=sys.stderr)
            return 2

    try:
        result = reset(args.email, password)
    except (ValueError, LookupError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(f"password reset for {result['email']};"
          f" {result['sessions_revoked']} session(s) revoked")
    return 0


if __name__ == "__main__":       # pragma: no cover - the CLI's own entry point
    raise SystemExit(main())
