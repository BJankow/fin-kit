"""Needs Postgres and the DB_ variables; works in a database of its own and drops it."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from tube.db import Settings
from tube.db.models import Base
from tube.enums import Action, Answer, Conviction, ExtractionStatus, HoldingPeriod, ProfileStatus, Provider, Stance
from tube.repositories.company_profiles import CompanyProfile, CompanyProfileRepository
from tube.repositories.creators import CreatorRecord, CreatorRepository
from tube.repositories.extractions import ExtractionRepository, Producer, StanceCount
from tube.repositories.videos import NewVideo, VideoRepository
from tube.schemas import Company, Insight, Quote, TranscriptLine


def run_in_own_database(check: Callable[[async_sessionmaker[AsyncSession]], Awaitable[None]]) -> None:
    async def run() -> None:
        url = Settings().url
        name = f"tube_e2e_{uuid4().hex[:8]}"
        server = create_async_engine(url, isolation_level="AUTOCOMMIT")
        async with server.connect() as connection:
            await connection.execute(text(f"CREATE DATABASE {name}"))
        engine = create_async_engine(url.set(database=name))
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            await check(async_sessionmaker(engine, expire_on_commit=False))
        finally:
            await engine.dispose()
            async with server.connect() as connection:
                await connection.execute(text(f"DROP DATABASE {name}"))
            await server.dispose()

    asyncio.run(run())


def build_listing(symbol: str) -> CompanyProfile:
    return CompanyProfile(
        status=ProfileStatus.FOUND,
        symbol=symbol,
        name="Synektik Spolka Akcyjna",
        exchange="WSE",
        sector=None,
        industry=None,
        description=None,
        currency=None,
        market_cap=None,
        beta=None,
        trailing_pe=None,
        source="yahoo_finance",
    )


def build_insight(summary: str, ticker: str | None = "SNT.WA") -> Insight:
    company = Company(
        name="Synektik",
        ticker=ticker,
        quotes=[Quote(text="trafiło do Synektiku", timestamp_s=953)],
        key_points=[],
        risks=[],
        owns_it=Answer.YES,
        paid_by_company=Answer.NO,
        action=Action.BUYING,
        holding_period=HoldingPeriod.LONG,
        summary=summary,
        conviction=Conviction.STRONG,
        stance=Stance.BULLISH,
    )
    return Insight(companies=[company], other_topics=[], summary="s", watch_score_reason="r", watch_score=5)


def build_producer(fingerprint: str) -> Producer:
    return Producer(
        provider=Provider.CLAUDE,
        model_requested="claude",
        git_commit="abcdef1",
        has_uncommitted_changes=False,
        fingerprint=fingerprint,
    )


def test_videos_are_found_once_and_wait_until_read() -> None:
    async def check(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        videos, extractions = VideoRepository(sessionmaker), ExtractionRepository(sessionmaker)
        new_videos = [
            NewVideo(id=video_id, title=video_id, published_at=datetime(2026, 12, day, tzinfo=UTC))
            for video_id, day in (("old", 1), ("new", 2))
        ]
        await CreatorRepository(sessionmaker).follow(CreatorRecord(id="UC1", name="Creator"))
        assert await videos.add_new("UC1", "Creator", new_videos) == 2
        assert await videos.add_new("UC1", "Renamed", new_videos) == 0
        assert [video.id for video in await videos.list_without_transcript(timedelta(days=7))] == ["new", "old"]
        assert await videos.list_never_read("v1", max_failures=2) == []

        for video_id in ("old", "new"):
            await videos.save_transcript(video_id, [TranscriptLine(start_s=1, text="words")])
        assert [video.creator_name for video in await videos.list_never_read("v1", 2)] == ["Renamed", "Renamed"]

        await extractions.save_failed("old", build_producer("v1"), "refusal")
        assert len(await videos.list_never_read("v1", 2)) == 2
        await extractions.save_failed("old", build_producer("v1"), "refusal")
        assert [video.id for video in await videos.list_never_read("v1", 2)] == ["new"]
        assert len(await videos.list_never_read("v2", 2)) == 2

        await extractions.save_done("new", build_producer("v1"), "claude", build_insight("first"), 1, [])
        assert [video.id for video in await videos.list_never_read("v2", 2)] == ["old"]

    run_in_own_database(check)


def test_rerun_replaces_what_is_shown_but_keeps_the_old_result() -> None:
    async def check(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        videos, extractions = VideoRepository(sessionmaker), ExtractionRepository(sessionmaker)
        await CreatorRepository(sessionmaker).follow(CreatorRecord(id="UC1", name="Creator"))
        await videos.add_new(
            "UC1", "Creator", [NewVideo(id="v", title="Title", published_at=datetime(2026, 12, 1, tzinfo=UTC))]
        )
        await extractions.save_done("v", build_producer("v1"), "claude", build_insight("first"), 3, ["invented"])
        await extractions.save_done("v", build_producer("v2"), "claude", build_insight("second"), 1, [])
        await extractions.save_failed("v", build_producer("v3"), "refusal")

        shown = (await extractions.find_shown(["v", "unknown"]))["v"]
        assert (shown.status, shown.producer.fingerprint) == (ExtractionStatus.DONE, "v2")
        # mentions are found through the listing that confirmed their spelling
        await CompanyProfileRepository(sessionmaker).save("synektik", build_listing("SNT.WA"))
        assert [mention.company.summary for mention in await extractions.list_mentions("SNT.WA")] == ["second"]
        async with sessionmaker() as session:
            stored = await session.execute(text("SELECT fingerprint, rejected_quotes FROM extractions ORDER BY id"))
            assert [tuple(row) for row in stored] == [("v1", ["invented"]), ("v2", []), ("v3", [])]

    run_in_own_database(check)


def test_removed_channel_keeps_its_videos_but_nothing_more_is_read() -> None:
    async def check(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        creators, videos = CreatorRepository(sessionmaker), VideoRepository(sessionmaker)
        creator_record = CreatorRecord(id="UC1", name="Creator")
        await creators.follow(creator_record)
        published_at = datetime(2026, 12, 1, tzinfo=UTC)
        new_videos = [NewVideo(id=video_id, title="Title", published_at=published_at) for video_id in ("read", "found")]
        await videos.add_new("UC1", "Creator", new_videos)
        await videos.save_transcript("read", [TranscriptLine(start_s=1, text="words")])

        async def waiting() -> list[int]:
            return [
                len(await creators.list_followed()),
                len(await videos.list_without_transcript(timedelta(days=7))),
                len(await videos.list_never_read("v1", 2)),
                await videos.is_followed("read"),
            ]

        assert await waiting() == [1, 1, 1, True]
        assert await creators.unfollow("UC1")
        assert not await creators.unfollow("UC1")
        assert await waiting() == [0, 0, 0, False]
        assert len(await videos.list_recent(10)) == 2
        assert len(await videos.list_recent(10, "UC1")) == 2
        assert await videos.list_recent(10, "UC9") == []

        await creators.follow(creator_record)
        assert await waiting() == [1, 1, 1, True]

    run_in_own_database(check)


def test_companies_count_current_results_and_take_the_newest_name() -> None:
    async def check(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        videos, extractions = VideoRepository(sessionmaker), ExtractionRepository(sessionmaker)
        await CreatorRepository(sessionmaker).follow(CreatorRecord(id="UC1", name="Creator"))
        await videos.add_new(
            "UC1",
            "Creator",
            [
                NewVideo(id=video_id, title=video_id, published_at=datetime(2026, 12, day, tzinfo=UTC))
                for video_id, day in (("old", 1), ("new", 2))
            ],
        )
        old_insight = build_insight("old")
        old_insight.companies[0].name = "Synektyk"
        await extractions.save_done("old", build_producer("v1"), "claude", old_insight, 1, [])
        await extractions.save_done("new", build_producer("v1"), "claude", build_insight("superseded"), 1, [])
        new_insight = build_insight("current")
        new_insight.companies[0].stance = Stance.BEARISH
        await extractions.save_done("new", build_producer("v2"), "claude", new_insight, 1, [])

        [company_record] = await extractions.list_companies()
        assert (company_record.key, company_record.name, company_record.ticker) == ("SNT.WA", "Synektik", "SNT.WA")
        assert company_record.summary == "current"
        assert (company_record.videos, company_record.creators) == (2, 1)
        assert company_record.last_mentioned_at == datetime(2026, 12, 2, tzinfo=UTC)
        assert company_record.stances == {
            Stance.BULLISH: StanceCount(videos=1, creators=1),
            Stance.BEARISH: StanceCount(videos=1, creators=1),
        }
        [recent_record] = await extractions.list_companies(published_after=datetime(2026, 12, 1, 12, tzinfo=UTC))
        assert recent_record.stances == {Stance.BEARISH: StanceCount(videos=1, creators=1)}

    run_in_own_database(check)
