from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from tube.enums import CompanyOrder, Period
from tube.services.channels import ChannelService
from tube.services.ideas import IdeaService
from tube.services.processing import ProcessingService
from tube.services.videos import VideoService, build_spelling_map

from .ago import ago
from .respell import respell


def build_router(
    video_service: VideoService,
    channel_service: ChannelService,
    idea_service: IdeaService,
    processing_service: ProcessingService,
) -> APIRouter:
    """Build the pages shown in Glance.

    :param video_service: gives them videos and companies.
    :param channel_service: gives them the followed channels.
    :param idea_service: sets the companies' opinions against their prices.
    :param processing_service: says how the processing step stands.
    :returns: the router.
    """
    router = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)
    templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
    templates.env.filters["respell"] = respell
    templates.env.filters["ago"] = ago

    @router.get("/")
    async def show_insights(request: Request) -> HTMLResponse:
        """Show the newest videos with their companies.

        :param request: the request.
        :returns: the page.
        """
        videos = await video_service.list_recent(limit=30)
        return templates.TemplateResponse(request, "insights.html", {"videos": videos})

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

    @router.get("/ideas")
    async def show_ideas(request: Request, period: Period = Period.QUARTER) -> HTMLResponse:
        """Show the companies with their opinions set against their prices, what stands out first.

        :param request: the request.
        :param period: counts only videos published within it.
        :returns: the page.
        """
        ideas = await idea_service.list_ideas(period)
        return templates.TemplateResponse(
            request, "ideas.html", {"ideas": ideas, "period": period, "periods": list(Period)}
        )

    @router.get("/companies/{company_key}")
    async def show_company(request: Request, company_key: str) -> HTMLResponse:
        """Show everything said about one company.

        :param request: the request.
        :param company_key: ticker, or the name when it has none.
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
        """Show the channels to browse, each with numbers about its videos.

        :param request: the request.
        :returns: the page.
        """
        channels = await channel_service.list_summaries()
        return templates.TemplateResponse(request, "channels.html", {"channels": channels})

    @router.get("/channels/{channel_id}")
    async def show_channel(request: Request, channel_id: str) -> HTMLResponse:
        """Show one channel's newest videos, as the Newest tab shows every channel's.

        :param request: the request.
        :param channel_id: YouTube channel ID.
        :returns: the page.
        """
        videos = await video_service.list_recent(limit=30, creator_id=channel_id)
        return templates.TemplateResponse(
            request, "insights.html", {"videos": videos, "channel_id": channel_id}, 200 if videos else 404
        )

    @router.get("/processing")
    async def show_processing(request: Request) -> HTMLResponse:
        """Show what waits to be processed, what each reader did lately and whether LM Studio answers.

        :param request: the request.
        :returns: the page.
        """
        status = await processing_service.get_status()
        return templates.TemplateResponse(request, "processing.html", {"status": status})

    @router.get("/settings")
    async def show_settings(request: Request) -> HTMLResponse:
        """Show the followed channels, with a form to add one and buttons to remove them.

        :param request: the request.
        :returns: the page.
        """
        channels = await channel_service.list_followed()
        return templates.TemplateResponse(request, "settings.html", {"channels": channels})

    return router
