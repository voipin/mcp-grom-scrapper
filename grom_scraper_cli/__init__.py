"""GROM Scraper CLI - Modular marketplace scraper."""

from .core.models import Listing, SearchConfig, ScraperConfig, ScraperResult
from .core.factory import create_scraper, get_available_scrapers, register_scraper
from .scrapers.facebook import FacebookMarketplaceScraper

__version__ = "1.0.0"
__all__ = [
    "Listing",
    "SearchConfig", 
    "ScraperConfig",
    "ScraperResult",
    "create_scraper",
    "get_available_scrapers",
    "register_scraper",
    "FacebookMarketplaceScraper",
]