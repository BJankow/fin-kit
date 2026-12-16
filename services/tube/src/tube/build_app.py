from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from youtube_transcript_api import YouTubeTranscriptApi

from tube.api.routers import channels, companies, discoveries, pages, prices, videos
from tube.clients.youtube import YoutubeClient
from tube.db import Settings as DbSettings
from tube.repositories.company_profiles import CompanyProfileRepository
from tube.repositories.creators import CreatorRepository
from tube.repositories.extractions import ExtractionRepository
from tube.repositories.prices import PriceRepository
from tube.repositories.videos import VideoRepository
from tube.services.channels import ChannelService, VideoDiscoverer
from tube.services.company_profiles import CompanyProfileService
from tube.services.extractions import ExtractionService, InsightChecker
from tube.services.ideas import IdeaService
from tube.services.prices import PriceService
from tube.services.videos import VideoService
from tube.settings import Settings


def build_app(settings: Settings, db_settings: DbSettings) -> FastAPI:
    """Build every collaborator once and the app around them.

    :param settings: settings of the service.
    :param db_settings: connection to Postgres.
    :returns: the app.
    """
    engine = create_async_engine(db_settings.url, pool_pre_ping=True)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    http_client = httpx.AsyncClient(timeout=30)

    youtube_client = YoutubeClient(http_client, YouTubeTranscriptApi())
    creator_repository = CreatorRepository(sessionmaker)
    video_repository = VideoRepository(sessionmaker)
    extraction_repository = ExtractionRepository(sessionmaker)
    company_profile_repository = CompanyProfileRepository(sessionmaker)
    extraction_service = ExtractionService(
        insight_checker=InsightChecker(),
        video_repository=video_repository,
        extraction_repository=extraction_repository,
        git_commit=settings.git_commit,
        has_uncommitted_changes=settings.has_uncommitted_changes,
    )
    video_service = VideoService(
        video_repository, extraction_repository, company_profile_repository, extraction_service
    )
    company_profile_service = CompanyProfileService(company_profile_repository)
    price_repository = PriceRepository(sessionmaker)
    price_service = PriceService(price_repository)
    idea_service = IdeaService(video_service, price_repository)
    video_discoverer = VideoDiscoverer(
        youtube_client=youtube_client,
        creator_repository=creator_repository,
        video_repository=video_repository,
    )
    channel_service = ChannelService(youtube_client, creator_repository)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        yield
        await http_client.aclose()
        await engine.dispose()

    app = FastAPI(title="Tube", lifespan=lifespan)
    api_router = APIRouter(prefix="/api")
    api_router.include_router(videos.build_router(video_service))
    api_router.include_router(channels.build_router(channel_service))
    api_router.include_router(discoveries.build_router(video_discoverer))
    api_router.include_router(companies.build_router(video_service, company_profile_service))
    api_router.include_router(prices.build_router(price_service))

    @api_router.get("/health", tags=["health"])
    async def check_health() -> dict[str, str]:
        """Say that the service answers."""
        return {"status": "ok"}

    app.include_router(api_router)
    app.include_router(pages.build_router(video_service, channel_service, idea_service))
    return app
