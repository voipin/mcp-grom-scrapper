"""Abstract base class for all marketplace scrapers."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, Tuple

from playwright.sync_api import Playwright, sync_playwright, Browser, BrowserContext, Page

from .models import Listing, SearchConfig, ScraperConfig, ScraperResult


class BaseScraper(ABC):
    """Abstract base class for marketplace scrapers."""
    
    def __init__(self, config: ScraperConfig):
        """Initialize the scraper with configuration."""
        self.config = config
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._geo: Optional[Tuple[float, float]] = None
    
    @property
    @abstractmethod
    def site_name(self) -> str:
        """Return the name of the marketplace site."""
        pass
    
    @property
    @abstractmethod
    def base_url(self) -> str:
        """Return the base URL of the marketplace site."""
        pass
    
    @property
    def storage_state_path(self) -> Optional[Path]:
        """Get the storage state path for this scraper."""
        if self.config.storage_state_path:
            return self.config.storage_state_path
        return Path(f".auth/{self.site_name.lower()}.json")
    
    def _launch(self) -> None:
        """Launch the browser and create context."""
        if self._playwright is None:
            self._playwright = sync_playwright().start()
        
        # Use Chromium for best compatibility
        self._browser = self._playwright.chromium.launch(
            headless=self.config.headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox",
            ]
        )
        
        # Prepare context options
        context_options = {
            "viewport": {
                "width": self.config.viewport_width,
                "height": self.config.viewport_height
            },
            "user_agent": self.config.user_agent or (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        }
        
        # Add storage state if it exists
        storage_path = self.storage_state_path
        if storage_path and storage_path.exists():
            context_options["storage_state"] = str(storage_path)
        
        # Add geolocation if set
        if self._geo is not None:
            context_options.update({
                "geolocation": {"latitude": self._geo[0], "longitude": self._geo[1]},
                "permissions": ["geolocation"],
            })
        
        self._context = self._browser.new_context(**context_options)
        self._page = self._context.new_page()
    
    def _ensure_launched(self) -> None:
        """Ensure browser is launched and page is available."""
        if self._page is None:
            self._launch()
    
    @abstractmethod
    def ensure_login(self, interactive: bool = True) -> bool:
        """
        Ensure the scraper is logged in.
        
        Args:
            interactive: Whether to allow interactive login if needed
            
        Returns:
            True if successfully logged in, False otherwise
        """
        pass
    
    @abstractmethod
    def setup_location(self, location_query: str) -> Optional[str]:
        """
        Set up location for searches.
        
        Args:
            location_query: Location to search (ZIP, city, etc.)
            
        Returns:
            Location ID/identifier for future searches, or None if failed
        """
        pass
    
    @abstractmethod
    def search(self, search_config: SearchConfig) -> ScraperResult:
        """
        Search the marketplace.
        
        Args:
            search_config: Configuration for the search
            
        Returns:
            ScraperResult with listings and metadata
        """
        pass
    
    def _dismiss_consents(self, page: Page) -> None:
        """Dismiss common consent banners. Override in subclasses as needed."""
        selectors = [
            "button:has-text('Accept')",
            "button:has-text('Allow')",
            "button:has-text('OK')",
            "button:has-text('Continue')",
            "[data-testid*='accept']",
            "[data-testid*='allow']",
        ]
        
        for sel in selectors:
            try:
                if page.is_visible(sel, timeout=2000):
                    page.click(sel)
                    time.sleep(1)
                    break
            except Exception:
                pass
    
    def _save_storage_state(self) -> None:
        """Save the current browser storage state."""
        if self._context and self.storage_state_path:
            self.storage_state_path.parent.mkdir(parents=True, exist_ok=True)
            self._context.storage_state(path=str(self.storage_state_path))
    
    def close(self) -> None:
        """Clean up browser resources."""
        try:
            if self._context is not None:
                self._context.close()
        except Exception:
            pass
        try:
            if self._browser is not None:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._playwright is not None:
                self._playwright.stop()
        except Exception:
            pass
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()