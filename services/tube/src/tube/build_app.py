from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from youtube_transcript_api import YouTubeTranscriptApi
from yt_dlp import YoutubeDL

from tube.api.routers import channels, discoveries, lookups, pages, prices, processing, profiles, signals, videos
from tube.clients.lm_studio import LmStudioClient
from tube.clients.lm_studio import Settings as LmStudioSettings
from tube.clients.windmill import Settings as WindmillSettings
from tube.clients.windmill import WindmillClient
from tube.clients.youtube import YOUTUBE_DL_OPTIONS, YoutubeClient
from tube.db import Settings as DbSettings
from tube.repositories.company_profiles import CompanyProfileRepository
from tube.repositories.creators import CreatorRepository
from tube.repositories.extractions import ExtractionRepository
from tube.repositories.lookups import LookupRepository
from tube.repositories.prices import PriceRepository
from tube.repositories.videos import VideoRepository
from tube.services.channels import ChannelService, VideoDiscoverer
from tube.services.company_profiles import CompanyProfileService
from tube.services.extractions import ExtractionService, InsightChecker
from tube.services.jobs import JobService
from tube.services.lookups import LookupService
from tube.services.prices import PriceService
from tube.services.processing import ProcessingService
from tube.services.signals import SignalService
from tube.services.videos import VideoService
from tube.settings import Settings


def build_app(
    settings: Settings,
    db_settings: DbSettings,
    lm_studio_settings: LmStudioSettings,
    windmill_settings: WindmillSettings,
) -> FastAPI:
    """Build every collaborator once and the app around them.

    :param settings: settings of the service.
    :param db_settings: connection to Postgres.
    :param lm_studio_settings: where the local model server is, to say whether it answers.
    :param windmill_settings: where Windmill is, to start a processing run.
    :returns: the app.
    """
    engine = create_async_engine(db_settings.url, pool_pre_ping=True)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    http_client = httpx.AsyncClient(timeout=30)

    youtube_client = YoutubeClient(http_client, YouTubeTranscriptApi(), YoutubeDL(YOUTUBE_DL_OPTIONS))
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
    lookup_service = LookupService(LookupRepository(sessionmaker))
    price_repository = PriceRepository(sessionmaker)
    price_service = PriceService(price_repository)
    signal_service = SignalService(video_service, price_repository)
    video_discoverer = VideoDiscoverer(
        youtube_client=youtube_client,
        creator_repository=creator_repository,
        video_repository=video_repository,
    )
    channel_service = ChannelService(youtube_client, creator_repository)
    windmill_client = WindmillClient(http_client, windmill_settings)
    processing_service = ProcessingService(
        extraction_service,
        video_service,
        extraction_repository,
        LmStudioClient(http_client, lm_studio_settings),
        windmill_client,
    )
    job_service = JobService(windmill_client, video_discoverer, extraction_service)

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
    api_router.include_router(profiles.build_router(company_profile_service))
    api_router.include_router(signals.build_router(video_service))
    api_router.include_router(lookups.build_router(lookup_service))
    api_router.include_router(prices.build_router(price_service))
    api_router.include_router(processing.build_router(processing_service))

    @api_router.get("/health", tags=["health"])
    async def check_health() -> dict[str, str]:
        """Say that the service answers."""
        return {"status": "ok"}

    app.include_router(api_router)
    app.include_router(
        pages.build_router(
            video_service, channel_service, signal_service, processing_service, video_discoverer, job_service
        )
    )
    return app
