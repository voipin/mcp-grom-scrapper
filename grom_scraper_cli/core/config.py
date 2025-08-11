"""Configuration management for scrapers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any, Optional

from .models import ScraperConfig


class ConfigManager:
    """Manages configuration for different scrapers."""
    
    def __init__(self, config_dir: Path = Path(".auth")):
        self.config_dir = config_dir
        self.config_dir.mkdir(parents=True, exist_ok=True)
    
    def get_config_file(self, site: str) -> Path:
        """Get the configuration file path for a site."""
        return self.config_dir / f"{site}_config.json"
    
    def load_config(self, site: str) -> Dict[str, Any]:
        """Load configuration for a site."""
        config_file = self.get_config_file(site)
        if config_file.exists():
            try:
                with open(config_file, 'r') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        return {}
    
    def save_config(self, site: str, config: Dict[str, Any]) -> None:
        """Save configuration for a site."""
        config_file = self.get_config_file(site)
        try:
            with open(config_file, 'w') as f:
                json.dump(config, f, indent=2)
        except IOError:
            pass
    
    def get_location_id(self, site: str) -> Optional[str]:
        """Get saved location ID for a site."""
        location_file = self.config_dir / f"{site}_location_id.txt"
        if location_file.exists():
            try:
                return location_file.read_text().strip()
            except IOError:
                pass
        return None
    
    def save_location_id(self, site: str, location_id: str) -> None:
        """Save location ID for a site."""
        location_file = self.config_dir / f"{site}_location_id.txt"
        try:
            location_file.write_text(location_id)
        except IOError:
            pass
    
    def create_scraper_config(
        self,
        site: str,
        headless: bool = True,
        email: Optional[str] = None,
        password: Optional[str] = None,
        **kwargs
    ) -> ScraperConfig:
        """Create a ScraperConfig with site-specific defaults."""
        # Load saved config
        saved_config = self.load_config(site)
        
        # Merge with provided values
        config_dict = {
            "headless": headless,
            "email": email,
            "password": password,
            **saved_config,
            **kwargs
        }
        
        # Set storage state path if not provided
        if "storage_state_path" not in config_dict or config_dict["storage_state_path"] is None:
            config_dict["storage_state_path"] = self.config_dir / f"{site}.json"
        
        # Create ScraperConfig
        return ScraperConfig(**{k: v for k, v in config_dict.items() if v is not None})
    
    def update_site_config(self, site: str, **kwargs) -> None:
        """Update configuration for a site."""
        config = self.load_config(site)
        config.update(kwargs)
        self.save_config(site, config)


# Global config manager instance
_config_manager = ConfigManager()


def get_config_manager() -> ConfigManager:
    """Get the global configuration manager."""
    return _config_manager


def get_location_id(site: str) -> Optional[str]:
    """Get saved location ID for a site."""
    return _config_manager.get_location_id(site)


def save_location_id(site: str, location_id: str) -> None:
    """Save location ID for a site."""
    _config_manager.save_location_id(site, location_id)


def create_scraper_config(site: str, **kwargs) -> ScraperConfig:
    """Create a ScraperConfig with site-specific defaults."""
    return _config_manager.create_scraper_config(site, **kwargs)