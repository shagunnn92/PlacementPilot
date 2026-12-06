"""Reset a local PlacementPilot account password without exposing the password."""

from getpass import getpass
from pathlib import Path
import sys

# Allow this helper to run directly from backend/scripts without installation.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal, engine
from app.models import User
from app.security import hash_password


def main() -> None:
    if engine.url.host not in {"localhost", "127.0.0.1", "::1"}:
        raise SystemExit("This helper only runs against a local PostgreSQL database.")

    with SessionLocal() as session:
        users = session.query(User).order_by(User.id).all()
        if not users:
            raise SystemExit("No PlacementPilot accounts found in the local database.")

        print("Local PlacementPilot accounts:")
        for user in users:
            print("- " + user.email)
        email = input("Email of the account to reset: ").strip().lower()
        user = session.query(User).filter_by(email=email).first()
        if user is None:
            raise SystemExit("No account found for that email; no changes made.")

        password = getpass("New password (at least 8 characters): ")
        confirmation = getpass("Type it again: ")
        if len(password) < 8:
            raise SystemExit("Password must be at least 8 characters; no changes made.")
        if password != confirmation:
            raise SystemExit("Passwords did not match; no changes made.")

        user.password_hash = hash_password(password)
        session.commit()
        print("Password reset. Existing uploaded evidence remains attached to this account.")


if __name__ == "__main__":
    main()
