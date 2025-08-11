"""Scraper factory for managing different marketplace scrapers."""

from __future__ import annotations

from typing import Dict, Type, Optional, List
from .base_scraper import BaseScraper
from .models import ScraperConfig


class ScraperRegistry:
    """Registry for marketplace scrapers."""
    
    def __init__(self):
        self._scrapers: Dict[str, Type[BaseScraper]] = {}
    
    def register(self, name: str, scraper_class: Type[BaseScraper]) -> None:
        """Register a scraper class with a name."""
        self._scrapers[name.lower()] = scraper_class
    
    def get_scraper_names(self) -> List[str]:
        """Get list of available scraper names."""
        return list(self._scrapers.keys())
    
    def create_scraper(self, name: str, config: ScraperConfig) -> BaseScraper:
        """Create a scraper instance by name."""
        name_lower = name.lower()
        if name_lower not in self._scrapers:
            available = ", ".join(self._scrapers.keys())
            raise ValueError(f"Unknown scraper '{name}'. Available: {available}")
        
        scraper_class = self._scrapers[name_lower]
        return scraper_class(config)
    
    def is_available(self, name: str) -> bool:
        """Check if a scraper is available."""
        return name.lower() in self._scrapers


# Global registry instance
_registry = ScraperRegistry()


def register_scraper(name: str, scraper_class: Type[BaseScraper]) -> None:
    """Register a scraper class globally."""
    _registry.register(name, scraper_class)


def get_available_scrapers() -> List[str]:
    """Get list of available scraper names."""
    return _registry.get_scraper_names()


def create_scraper(name: str, config: ScraperConfig) -> BaseScraper:
    """Create a scraper instance by name."""
    return _registry.create_scraper(name, config)


def is_scraper_available(name: str) -> bool:
    """Check if a scraper is available."""
    return _registry.is_available(name)


# Auto-register available scrapers
def _auto_register_scrapers():
    """Automatically register available scrapers."""
    try:
        from ..scrapers.facebook import FacebookMarketplaceScraper
        register_scraper("facebook", FacebookMarketplaceScraper)
        register_scraper("fb", FacebookMarketplaceScraper)  # Alias
    except ImportError:
        pass


# Register scrapers on module import
_auto_register_scrapers()