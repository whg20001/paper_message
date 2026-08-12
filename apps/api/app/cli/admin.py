import argparse
import asyncio
import sys
import uuid

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import create_database_engine, create_session_factory
from app.models.user import User
from app.repositories.sessions import revoke_user_sessions
from app.services.audit import record_audit_event


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli.admin")
    subcommands = parser.add_subparsers(dest="command", required=True)
    set_role = subcommands.add_parser("set-role")
    set_role.add_argument("--user-id", required=True, type=uuid.UUID)
    set_role.add_argument("--role", required=True, choices=("user", "admin"))
    return parser


async def _set_role(user_id: uuid.UUID, role: str) -> int:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            user = await db.scalar(select(User).where(User.id == user_id).with_for_update())
            if user is None:
                print(f"user not found: {user_id}")
                return 3
            changed = user.role != role
            if changed:
                user.role = role
                await revoke_user_sessions(db, user.id)
            await record_audit_event(
                db,
                event_type="admin.role.set",
                outcome="success" if changed else "no_op",
                actor_role="system",
                target_type="user",
                target_id=str(user.id),
                safe_details={
                    "result_status": "role_updated" if changed else "role_unchanged",
                    "role": role,
                },
            )
            await db.commit()
            print(f"role command completed: {user_id}")
            return 0
    finally:
        await engine.dispose()


def main() -> int:
    args = _parser().parse_args()
    try:
        if args.command == "set-role":
            return asyncio.run(_set_role(args.user_id, args.role))
    except Exception:
        print("role command failed", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
