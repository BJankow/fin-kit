from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from tube.enums import CompanyOrder, Period
from tube.services.channels import ChannelService, VideoDiscoverer
from tube.services.jobs import JobService
from tube.services.processing import ProcessingService
from tube.services.signals import SignalService
from tube.services.videos import VideoService, build_spelling_map

from .ago import ago
from .respell import respell


def build_router(
    video_service: VideoService,
    channel_service: ChannelService,
    signal_service: SignalService,
    processing_service: ProcessingService,
    video_discoverer: VideoDiscoverer,
    job_service: JobService,
) -> APIRouter:
    """Build the pages shown in Glance.

    :param video_service: gives them videos and companies.
    :param channel_service: gives them the followed channels.
    :param signal_service: sets the companies' opinions against their prices.
    :param processing_service: says how the processing step stands.
    :param video_discoverer: says how far a running discovery got.
    :param job_service: lists the jobs.
    :returns: the router.
    """
    router = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)
    templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
    templates.env.filters["respell"] = respell
    templates.env.filters["ago"] = ago

    @router.get("/")
    async def open_first_tab() -> RedirectResponse:
        """Open the first tab, Signals, as Glance's Insights page does.

        :returns: the redirect.
        """
        return RedirectResponse("/signals")

    @router.get("/newest")
    async def show_insights(request: Request) -> HTMLResponse:
        """Show the newest videos with their companies.

        :param request: the request.
        :returns: the page.
        """
        videos = await video_service.list_recent(limit=30)
        claimed = await video_service.list_claimed()
        return templates.TemplateResponse(request, "insights.html", {"videos": videos, "claimed": claimed})

    @router.get("/companies")
    async def show_companies(
        request: Request, period: Period = Period.QUARTER, order: CompanyOrder = CompanyOrder.BALANCE, find: str = ""
    ) -> HTMLResponse:
        """Show every company mentioned within a period.

        :param request: the request.
        :param period: counts only videos published within it.
        :param order: how to sort them.
        :param find: words that must all be in the name or ticker.
        :returns: the page.
        """
        company_list = await video_service.list_companies(period, order, find)
        return templates.TemplateResponse(
            request,
            "companies.html",
            {
                "companies": company_list.companies,
                "unconfirmed": company_list.unconfirmed,
                "period": period,
                "periods": list(Period),
                "order": order,
                "orders": list(CompanyOrder),
                "find": find,
            },
        )

    @router.get("/signals")
    async def show_signals(request: Request, period: Period = Period.QUARTER) -> HTMLResponse:
        """Show the companies with their opinions set against their prices, what stands out first.

        :param request: the request.
        :param period: counts only videos published within it.
        :returns: the page.
        """
        company_signals = await signal_service.list_company_signals(period)
        return templates.TemplateResponse(
            request, "signals.html", {"company_signals": company_signals, "period": period, "periods": list(Period)}
        )

    @router.get("/companies/{company_key:path}")
    async def show_company(request: Request, company_key: str) -> HTMLResponse:
        """Show everything said about one company.

        :param request: the request.
        :param company_key: the listing's ticker, or a spelling's key (its lower-case name).
        :returns: the page.
        """
        mentions = await video_service.list_mentions(company_key)
        listing = await video_service.find_listing(company_key)
        companies = [mention.company for mention in mentions]
        spellings = build_spelling_map({company.key: listing for company in companies}, companies) if listing else {}
        return templates.TemplateResponse(
            request,
            "company.html",
            {"company_key": company_key, "mentions": mentions, "listing": listing, "spellings": spellings},
            200 if mentions else 404,
        )

    @router.get("/channels")
    async def show_channels(request: Request) -> HTMLResponse:
        """Show the channels to browse, each with numbers about its videos, and how processing them stands.

        :param request: the request.
        :returns: the page.
        """
        channels = await channel_service.list_summaries()
        status = await processing_service.get_status()
        return templates.TemplateResponse(
            request,
            "channels.html",
            {"channels": channels, "status": status, "discovery": video_discoverer.progress},
        )

    @router.get("/channels/{channel_id}")
    async def show_channel(request: Request, channel_id: str) -> HTMLResponse:
        """Show one channel's newest videos, as the Newest tab shows every channel's.

        :param request: the request.
        :param channel_id: YouTube channel ID.
        :returns: the page.
        """
        videos = await video_service.list_recent(limit=30, creator_id=channel_id)
        claimed = await video_service.list_claimed()
        return templates.TemplateResponse(
            request,
            "insights.html",
            {"videos": videos, "channel_id": channel_id, "claimed": claimed},
            200 if videos else 404,
        )

    @router.get("/jobs")
    async def show_jobs(request: Request) -> HTMLResponse:
        """Show the jobs going now and those that finished lately.

        :param request: the request.
        :returns: the page.
        """
        job_list = await job_service.list_jobs()
        return templates.TemplateResponse(request, "jobs.html", {"job_list": job_list})

    @router.get("/settings")
    async def show_settings(request: Request) -> HTMLResponse:
        """Show the followed channels, with a form to add one and buttons to remove them.

        :param request: the request.
        :returns: the page.
        """
        channels = await channel_service.list_followed()
        return templates.TemplateResponse(request, "settings.html", {"channels": channels})

    return router
