from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.journal import Journal, JournalISSN


async def get_journal_by_alias(session: AsyncSession, issn: str) -> Journal | None:
    return cast(
        Journal | None,
        await session.scalar(select(Journal).join(JournalISSN).where(JournalISSN.issn == issn)),
    )


async def get_journal_aliases(session: AsyncSession, journal_id: int) -> list[JournalISSN]:
    return list(
        (
            await session.scalars(
                select(JournalISSN)
                .where(JournalISSN.journal_id == journal_id)
                .order_by(JournalISSN.issn)
            )
        ).all()
    )
