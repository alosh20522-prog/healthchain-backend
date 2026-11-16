import argparse
import asyncio
import getpass

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User


async def create_admin(email: str, full_name: str) -> None:
    password = getpass.getpass("Admin password (minimum 10 characters): ")
    if len(password) < 10:
        raise SystemExit("Password must contain at least 10 characters")
    async with SessionLocal() as db:
        if await db.scalar(select(User.id).where(User.email == email.lower())):
            raise SystemExit("An account with this email already exists")
        db.add(User(email=email.lower(), full_name=full_name, password_hash=hash_password(password), role="admin"))
        await db.commit()
    print(f"Admin account created: {email}")


async def reset_admin_password(email: str) -> None:
    email = email.strip().lower()
    password = getpass.getpass("New admin password (minimum 10 characters): ")
    confirmation = getpass.getpass("Confirm new admin password: ")
    if len(password) < 10:
        raise SystemExit("Password must contain at least 10 characters")
    if password != confirmation:
        raise SystemExit("Passwords do not match; no changes were saved")

    async with SessionLocal() as db:
        account = await db.scalar(select(User).where(User.email == email, User.role == "admin"))
        if account is None:
            raise SystemExit("Admin account not found; check the email address")
        account.password_hash = hash_password(password)
        account.status = "active"
        await db.commit()
    print(f"Admin password reset and account activated: {email}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Wasil Platform administrative tasks")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    reset = commands.add_parser("reset-admin-password")
    reset.add_argument("--email", required=True)
    args = parser.parse_args()
    if args.command == "create-admin":
        asyncio.run(create_admin(args.email, args.name))
    elif args.command == "reset-admin-password":
        asyncio.run(reset_admin_password(args.email))


if __name__ == "__main__":
    main()
