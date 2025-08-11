"""Common data models for all scrapers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Dict, Any


@dataclass
class Listing:
    """A marketplace listing with common fields across all sites."""
    url: str
    price: Optional[str] = None
    year: Optional[int] = None
    title: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    images: Optional[list[str]] = None
    site: Optional[str] = None  # Which site this listing came from
    
    def __post_init__(self):
        """Normalize the URL to remove query params and fragments."""
        if self.url:
            self.url = self.url.split("?")[0].split("#")[0]


@dataclass
class SearchConfig:
    """Configuration for a search operation."""
    query: str
    limit: int = 20
    location_id: Optional[str] = None
    zip_code: Optional[str] = None
    radius_km: int = 80
    strict_local: bool = True
    timeout_minutes: int = 10
    
    def __post_init__(self):
        """Validate configuration values."""
        if self.limit < 1:
            raise ValueError("limit must be at least 1")
        if self.radius_km < 1:
            raise ValueError("radius_km must be at least 1")
        if self.timeout_minutes < 1:
            raise ValueError("timeout_minutes must be at least 1")


@dataclass
class ScraperConfig:
    """Configuration for scraper behavior."""
    headless: bool = True
    storage_state_path: Optional[Path] = None
    show_debug: bool = False
    user_agent: Optional[str] = None
    viewport_width: int = 1280
    viewport_height: int = 900
    
    # Authentication
    email: Optional[str] = None
    password: Optional[str] = None
    
    # Site-specific settings
    site_specific: Dict[str, Any] = None
    
    def __post_init__(self):
        """Initialize site-specific settings if not provided."""
        if self.site_specific is None:
            self.site_specific = {}


@dataclass
class ScraperResult:
    """Result of a scraper operation."""
    listings: list[Listing]
    total_found: int
    verified_count: int
    search_time_seconds: float
    site: str
    success: bool = True
    error_message: Optional[str] = None
    
    @property
    def success_rate(self) -> float:
        """Calculate the success rate of verification."""
        if self.total_found == 0:
            return 0.0
        return self.verified_count / self.total_found