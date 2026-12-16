from fastapi import APIRouter, status

from tube.services.prices import PriceService, PriceToFetch

from .schemas import PriceSeries


def build_router(price_service: PriceService) -> APIRouter:
    """Build the routes about stock prices.

    :param price_service: keeps the prices.
    :returns: the router.
    """
    router = APIRouter(prefix="/prices", tags=["prices"])

    @router.get("/waiting")
    async def list_waiting() -> list[PriceToFetch]:
        """List the confirmed listings with daily prices missing, for a fetcher to fill.

        \f
        :returns: each listing with the first day to fetch.
        """
        return await price_service.list_waiting()

    @router.put("/{symbol}", status_code=status.HTTP_204_NO_CONTENT)
    async def save(symbol: str, price_series: PriceSeries) -> None:
        """Store a listing's daily prices, replacing those of the same days.

        \f
        :param symbol: ticker the stock data uses, as the waiting list gives it.
        :param price_series: the prices, with their source.
        """
        await price_service.save(symbol, price_series.prices, price_series.source)

    return router
