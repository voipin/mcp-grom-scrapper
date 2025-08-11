import os
import sys
from pathlib import Path
from typing import Optional

import typer
from dotenv import load_dotenv
from rich import print

from .core.factory import create_scraper, get_available_scrapers, is_scraper_available
from .core.models import ScraperConfig, SearchConfig
from .core.config import get_location_id, save_location_id, create_scraper_config
from .scrapers.facebook import FacebookMarketplaceScraper

app = typer.Typer(add_completion=False, help="CLI to search Facebook Marketplace and print listing URLs.")


@app.callback()
def main_callback(
    ctx: typer.Context,
    env_file: Optional[Path] = typer.Option(
        default=None,
        help="Path to a .env file containing FB_EMAIL and FB_PASSWORD.",
    ),
):
    # Load .env early so commands can read env vars
    if env_file is not None:
        load_dotenv(dotenv_path=str(env_file))
    else:
        load_dotenv()


@app.command()
def setup_location(
    site: str = typer.Option("facebook", help="Marketplace site to set up location for"),
    save: bool = typer.Option(True, help="Save the captured location ID to .auth/location_id.txt"),
    headless: bool = typer.Option(False, help="Run browser headless (not recommended for location setup)"),
):
    """Interactive setup to find and save your marketplace location ID.
    
    This opens a browser where you can set your location, then captures and saves the location ID
    for use in future searches. This ensures accurate local results.
    """
    # Validate site
    if not is_scraper_available(site):
        available = ", ".join(get_available_scrapers())
        print(f"[red]❌ Unknown site '{site}'. Available: {available}[/red]")
        raise typer.Exit(code=1)
    
    print(f"[bold blue]🔍 Setting up your {site.title()} Marketplace location...[/bold blue]")
    print()
    print("This will:")
    print(f"  1. Open {site.title()} Marketplace in a browser")
    print("  2. Let you set your preferred location")
    print("  3. Capture the location ID for future use")
    print("  4. Save it so you don't need to do this again")
    print()
    
    if headless:
        print("[yellow]⚠️  Headless mode not recommended for location setup. Consider using --no-headless[/yellow]")
    
    # Create scraper config
    config = create_scraper_config(site, headless=headless, show_debug=True)
    scraper = create_scraper(site, config)
    try:
        # Ensure we're logged in first
        print("[bold blue]Checking login status...[/bold blue]")
        
        # Prompt for credentials if needed
        email = os.getenv("FB_EMAIL")
        password = os.getenv("FB_PASSWORD")
        
        if not email:
            email = typer.prompt(f"{site.title()} email")
        if not password:
            password = typer.prompt(f"{site.title()} password", hide_input=True)
        
        # Set credentials in config
        config.email = email
        config.password = password
        
        # For Facebook scraper, use the specific method
        if isinstance(scraper, FacebookMarketplaceScraper):
            login_result = scraper.ensure_login_with_feedback(email=email, password=password)
        else:
            login_result = scraper.ensure_login(interactive=True)
        if not login_result:
            print("[red]❌ Login required for location setup[/red]")
            raise typer.Exit(code=1)
        
        print("[green]✅ Login successful[/green]")
        print()
        
        # Capture location ID
        if isinstance(scraper, FacebookMarketplaceScraper):
            location_id = scraper.capture_location_with_guidance()
        else:
            # For other scrapers, use the generic setup_location method
            location_id = scraper.setup_location("interactive")
        
        if location_id:
            print(f"[green]🎉 Successfully captured location ID: {location_id}[/green]")
            
            if save:
                # Save location ID using config manager
                save_location_id(site, location_id)
                print(f"[green]💾 Saved location ID for {site}[/green]")
                print()
                print("[bold green]✅ Setup complete![/bold green]")
                print(f"You can now use: [cyan]--location-id {location_id} --site {site}[/cyan]")
                print("Or the system will automatically use the saved location ID.")
            else:
                print(f"[yellow]Location ID: {location_id}[/yellow]")
                print("Use this with: [cyan]--location-id {location_id}[/cyan]")
        else:
            print("[red]❌ Could not capture location ID[/red]")
            raise typer.Exit(code=1)
            
    except KeyboardInterrupt:
        print("\n[red]Setup cancelled by user[/red]")
        raise typer.Exit(code=1)
    except Exception as e:
        print(f"[red]Setup failed: {e}[/red]")
        raise typer.Exit(code=1)
    finally:
        scraper.close()


@app.command()
def list_sites():
    """List available marketplace sites."""
    sites = get_available_scrapers()
    if sites:
        print("[bold blue]Available marketplace sites:[/bold blue]")
        for site in sorted(sites):
            print(f"  • {site}")
        print()
        print(f"Use --site <name> to specify which site to use.")
    else:
        print("[red]No marketplace sites available[/red]")


@app.command()
def show_location(
    site: str = typer.Option("facebook", help="Marketplace site to show location for"),
):
    """Show the currently saved location ID for a site."""
    if not is_scraper_available(site):
        available = ", ".join(get_available_scrapers())
        print(f"[red]❌ Unknown site '{site}'. Available: {available}[/red]")
        raise typer.Exit(code=1)
    
    location_id = get_location_id(site)
    if location_id:
        print(f"[green]📍 Current saved location ID for {site}: {location_id}[/green]")
    else:
        print(f"[yellow]⚠️  No location ID saved for {site}[/yellow]")
        print(f"💡 Run '[cyan]python -m grom_scraper_cli.cli setup-location --site {site}[/cyan]' to set up your location.")


@app.command()
def resolve_location(
    zip_code: str = typer.Argument(..., help="US ZIP code to center near (used only as a visual reference)"),
    headless: bool = typer.Option(False, help="Run browser headless when capturing location (defaults to headed)"),
):
    """Open a Marketplace search so you can set location manually, then prints the location path segment to use with --location-id."""
    scraper = FacebookMarketplaceScraper(headless=headless)
    try:
        seg = scraper.capture_location_segment()
        if seg:
            print(seg)
        else:
            raise typer.Exit(code=1)
    finally:
        scraper.close()


@app.command()
def autoresolve_location(
    query: str = typer.Argument(..., help="ZIP code or City, ST to resolve (e.g., '98665' or 'Vancouver, WA')"),
    headed: bool = typer.Option(True, help="Open a visible browser for reliability (default True)"),
    save: bool = typer.Option(True, help="Save the resolved location segment to .auth/location_id.txt"),
):
    """Programmatically set the Marketplace location via UI and print the location path segment."""
    scraper = FacebookMarketplaceScraper(headless=not headed)
    try:
        seg = scraper.auto_resolve_location_segment(query=query, headed=headed)
        if not seg:
            raise typer.Exit(code=1)
        print(seg)
        if save:
            out = Path(".auth/location_id.txt")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(seg)
            print(f"STATUS: saved location segment to {out}")
    finally:
        scraper.close()


@app.command()
def search(
    query: str = typer.Argument("honda grom", help="Search query, e.g., 'honda grom'"),
    site: str = typer.Option("facebook", help="Marketplace site to search"),
    limit: int = typer.Option(20, min=1, max=500, help="Maximum number of listing URLs to return"),
    headless: bool = typer.Option(True, help="Run browser in headless mode (default True)"),
    storage_state: Optional[Path] = typer.Option(None, help="Path to Playwright storage state JSON for reusing an authenticated session"),
    # Location options
    location_id: Optional[str] = typer.Option(None, help="Marketplace location path segment (auto-detected from saved location if not provided)"),
    radius_km: int = typer.Option(80, min=1, max=500, help="Search radius in kilometers (approximate)") ,
    # Deprecated: zip-based resolution is flaky when logged-out; prefer --location-id
    zip_code: Optional[str] = typer.Option(None, help="(Deprecated) US ZIP code to search near; prefer --location-id"),
    # Login options
    email: Optional[str] = typer.Option(None, help="Email (or set FB_EMAIL in environment)"),
    password: Optional[str] = typer.Option(None, help="Password (or set FB_PASSWORD in environment)"),
    strict_local: bool = typer.Option(True, help="Require verifying listing location within radius; drop if unknown"),
    timeout_minutes: int = typer.Option(10, min=1, max=60, help="Maximum time to spend searching (minutes)"),
    show: bool = typer.Option(False, help="Print additional debug information"),
):
    """Search marketplace and print listing URLs to stdout.
    
    Note: Login is required for accurate location-based results. The system will prompt for credentials if needed.
    """
    # Validate site
    if not is_scraper_available(site):
        available = ", ".join(get_available_scrapers())
        print(f"[red]❌ Unknown site '{site}'. Available: {available}[/red]")
        raise typer.Exit(code=1)
    
    # Resolve credentials
    user_email = email or os.getenv("FB_EMAIL")
    user_password = password or os.getenv("FB_PASSWORD")
    
    # Resolve location ID
    if not location_id:
        # Try to load from saved location
        location_id = get_location_id(site)
        if location_id:
            print(f"[blue]📍 Using saved location ID: {location_id}[/blue]")
        else:
            print(f"[yellow]⚠️  No location ID provided and none saved for {site}.[/yellow]")
            print(f"💡 Run '[cyan]python -m grom_scraper_cli.cli setup-location --site {site}[/cyan]' to set up your location first.")
            print("   Or provide --location-id manually.")
            raise typer.Exit(code=1)

    if show:
        print(f"[bold cyan]Site:[/bold cyan] {site}")
        print(f"[bold cyan]Query:[/bold cyan] {query}")
        print(f"[bold cyan]Headless:[/bold cyan] {headless}")
        if storage_state:
            print(f"[bold cyan]Storage state:[/bold cyan] {storage_state}")
        if location_id:
            print(f"[bold cyan]Location ID:[/bold cyan] {location_id}")
        if zip_code:
            print(f"[bold cyan]ZIP (deprecated):[/bold cyan] {zip_code}")
        print(f"[bold cyan]Radius (km):[/bold cyan] {radius_km}")

    # Prompt for credentials if not provided
    if not user_email:
        user_email = typer.prompt(f"{site.title()} email")
    if not user_password:
        user_password = typer.prompt(f"{site.title()} password", hide_input=True)

    print(f"[bold blue]Checking {site.title()} login status...[/bold blue]")
    
    # Create scraper config
    config = create_scraper_config(
        site,
        headless=headless,
        storage_state_path=storage_state,
        show_debug=show,
        email=user_email,
        password=user_password,
    )
    
    scraper = create_scraper(site, config)

    try:
        # Always ensure we're logged in before searching
        if isinstance(scraper, FacebookMarketplaceScraper):
            login_result = scraper.ensure_login_with_feedback(email=user_email, password=user_password)
        else:
            login_result = scraper.ensure_login(interactive=True)
            
        if not login_result:
            print(f"[red]❌ Login failed. Cannot proceed without valid {site.title()} authentication.[/red]")
            print("[yellow]💡 Tips:[/yellow]")
            print("   • Check your email/password are correct")
            print("   • If you got a device verification request, make sure you approved it")
            print("   • For 2FA codes, try running with --no-headless")
            print("   • Wait a few minutes and try again if the site is rate-limiting")
            raise typer.Exit(code=1)
        
        print(f"[green]✅ Successfully logged in to {site.title()}[/green]")
        print(f"[bold blue]Searching for '{query}' in location: {location_id}...[/bold blue]")
        
        # Create search config
        search_config = SearchConfig(
            query=query,
            limit=limit,
            location_id=location_id,
            zip_code=zip_code,
            radius_km=radius_km,
            strict_local=strict_local,
            timeout_minutes=timeout_minutes,
        )
        
        result = scraper.search(search_config)
        
        if result.listings:
            print(f"[green]Found {len(result.listings)} verified listings:[/green]")
            for listing in result.listings:
                year_txt = str(listing.year) if listing.year else "-"
                price_txt = listing.price or "-"
                site_txt = f"[{listing.site}]" if listing.site else ""
                print(f"{year_txt} | {price_txt} | {listing.url} {site_txt}")
        else:
            print("[yellow]No verified listings found matching your criteria.[/yellow]")
            
    except KeyboardInterrupt:
        print("\n[red]Interrupted by user[/red]")
        raise typer.Exit(code=1)
    except Exception as e:
        print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)
    finally:
        scraper.close()


if __name__ == "__main__":
    app()
