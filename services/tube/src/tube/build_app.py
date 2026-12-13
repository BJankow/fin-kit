import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from datetime import timedelta

import httpx
from anthropic import AsyncAnthropic
from fastapi import APIRouter, FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from youtube_transcript_api import YouTubeTranscriptApi

from tube.api.routers import channels, companies, pages, videos
from tube.clients.llm import ClaudeClient, ExtractionConfig
from tube.clients.llm import Settings as LlmSettings
from tube.clients.youtube import YoutubeClient
from tube.db import Settings as DbSettings
from tube.repositories.creators import CreatorRepository
from tube.repositories.extractions import ExtractionRepository, Producer
from tube.repositories.videos import VideoRepository
from tube.services.channels import ChannelService, ChannelWatcher
from tube.services.extractions import ExtractionService, InsightChecker
from tube.services.videos import VideoService
from tube.settings import Settings


def build_app(settings: Settings, db_settings: DbSettings, llm_settings: LlmSettings) -> FastAPI:
    """Build every collaborator once and the app around them.

    :param settings: settings of the service.
    :param db_settings: connection to Postgres.
    :param llm_settings: access to the Claude API.
    :returns: the app; it starts watching the channels when it starts.
    """
    engine = create_async_engine(db_settings.url, pool_pre_ping=True)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    http_client = httpx.AsyncClient(timeout=30)
    anthropic = AsyncAnthropic(api_key=llm_settings.api_key.get_secret_value())
    extraction_config = ExtractionConfig.load()

    youtube_client = YoutubeClient(http_client, YouTubeTranscriptApi())
    creator_repository = CreatorRepository(sessionmaker)
    video_repository = VideoRepository(sessionmaker)
    extraction_repository = ExtractionRepository(sessionmaker)
    extraction_service = ExtractionService(
        llm_client=ClaudeClient(anthropic, extraction_config),
        insight_checker=InsightChecker(),
        video_repository=video_repository,
        extraction_repository=extraction_repository,
        producer=Producer(
            model_requested=extraction_config.model,
            git_commit=settings.git_commit,
            has_uncommitted_changes=settings.has_uncommitted_changes,
            fingerprint=extraction_config.fingerprint,
        ),
    )
    video_service = VideoService(
        video_repository, extraction_repository, extraction_service, extraction_config.fingerprint
    )
    channel_watcher = ChannelWatcher(
        youtube_client=youtube_client,
        creator_repository=creator_repository,
        video_repository=video_repository,
        extraction_service=extraction_service,
        poll_interval=timedelta(minutes=settings.poll_minutes),
    )
    channel_service = ChannelService(youtube_client, creator_repository, channel_watcher)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        watching = asyncio.create_task(channel_watcher.run())
        yield
        watching.cancel()
        with suppress(asyncio.CancelledError):
            await watching
        await http_client.aclose()
        await anthropic.close()
        await engine.dispose()

    app = FastAPI(title="Tube", lifespan=lifespan)
    api_router = APIRouter(prefix="/api")
    api_router.include_router(videos.build_router(video_service))
    api_router.include_router(channels.build_router(channel_service))
    api_router.include_router(companies.build_router(video_service))

    @api_router.get("/health", tags=["health"])
    async def check_health() -> dict[str, str]:
        """Say that the service answers."""
        return {"status": "ok"}

    app.include_router(api_router)
    app.include_router(pages.build_router(video_service, channel_service))
    return app
