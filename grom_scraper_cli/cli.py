import os
import os
import sys
from pathlib import Path
from typing import Optional

import typer
from dotenv import load_dotenv
from rich import print

from .fb import FacebookMarketplaceScraper, Listing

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
    save: bool = typer.Option(True, help="Save the captured location ID to .auth/location_id.txt"),
    headless: bool = typer.Option(False, help="Run browser headless (not recommended for location setup)"),
):
    """Interactive setup to find and save your Facebook Marketplace location ID.
    
    This opens a browser where you can set your location, then captures and saves the location ID
    for use in future searches. This ensures accurate local results.
    """
    print("[bold blue]🔍 Setting up your Facebook Marketplace location...[/bold blue]")
    print()
    print("This will:")
    print("  1. Open Facebook Marketplace in a browser")
    print("  2. Let you set your preferred location")
    print("  3. Capture the location ID for future use")
    print("  4. Save it so you don't need to do this again")
    print()
    
    if headless:
        print("[yellow]⚠️  Headless mode not recommended for location setup. Consider using --no-headless[/yellow]")
    
    scraper = FacebookMarketplaceScraper(headless=headless, show=True)
    try:
        # Ensure we're logged in first
        print("[bold blue]Checking login status...[/bold blue]")
        
        # Prompt for credentials if needed
        fb_email = os.getenv("FB_EMAIL")
        fb_password = os.getenv("FB_PASSWORD")
        
        if not fb_email:
            fb_email = typer.prompt("Facebook email")
        if not fb_password:
            fb_password = typer.prompt("Facebook password", hide_input=True)
        
        login_result = scraper.ensure_login_with_feedback(email=fb_email, password=fb_password)
        if not login_result:
            print("[red]❌ Login required for location setup[/red]")
            raise typer.Exit(code=1)
        
        print("[green]✅ Login successful[/green]")
        print()
        
        # Capture location ID
        location_id = scraper.capture_location_with_guidance()
        
        if location_id:
            print(f"[green]🎉 Successfully captured location ID: {location_id}[/green]")
            
            if save:
                # Save to file
                location_file = Path(".auth/location_id.txt")
                location_file.parent.mkdir(parents=True, exist_ok=True)
                location_file.write_text(location_id)
                print(f"[green]💾 Saved location ID to {location_file}[/green]")
                print()
                print("[bold green]✅ Setup complete![/bold green]")
                print(f"You can now use: [cyan]--location-id {location_id}[/cyan]")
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
def show_location():
    """Show the currently saved location ID."""
    location_file = Path(".auth/location_id.txt")
    if location_file.exists():
        location_id = location_file.read_text().strip()
        print(f"[green]📍 Current saved location ID: {location_id}[/green]")
        print(f"[blue]💾 Saved in: {location_file}[/blue]")
    else:
        print("[yellow]⚠️  No location ID saved[/yellow]")
        print("💡 Run '[cyan]python -m grom_scraper_cli.cli setup-location[/cyan]' to set up your location.")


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
    limit: int = typer.Option(20, min=1, max=500, help="Maximum number of listing URLs to return"),
    headless: bool = typer.Option(True, help="Run browser in headless mode (default True)"),
    storage_state: Path = typer.Option(
        Path(".auth/facebook.json"),
        help="Path to Playwright storage state JSON for reusing an authenticated session.",
    ),
    # Location options
    location_id: Optional[str] = typer.Option(None, help="Facebook Marketplace location path segment (auto-detected from saved location if not provided)"),
    radius_km: int = typer.Option(80, min=1, max=500, help="Search radius in kilometers (approximate)") ,
    # Deprecated: zip-based resolution is flaky when logged-out; prefer --location-id
    zip_code: Optional[str] = typer.Option(None, help="(Deprecated) US ZIP code to search near; prefer --location-id"),
    # Login options
    email: Optional[str] = typer.Option(None, help="Facebook email (or set FB_EMAIL in environment)"),
    password: Optional[str] = typer.Option(None, help="Facebook password (or set FB_PASSWORD in environment)"),
    strict_local: bool = typer.Option(True, help="Require verifying listing location within radius; drop if unknown"),
    timeout_minutes: int = typer.Option(10, min=1, max=60, help="Maximum time to spend searching (minutes)"),
    show: bool = typer.Option(False, help="Print additional debug information"),
):
    """Search Facebook Marketplace and print listing URLs to stdout.
    
    Note: Login is required for accurate location-based results. The system will prompt for credentials if needed.
    """
    # Resolve credentials
    fb_email = email or os.getenv("FB_EMAIL")
    fb_password = password or os.getenv("FB_PASSWORD")
    
    # Resolve location ID
    if not location_id:
        # Try to load from saved file
        location_file = Path(".auth/location_id.txt")
        if location_file.exists():
            location_id = location_file.read_text().strip()
            print(f"[blue]📍 Using saved location ID: {location_id}[/blue]")
        else:
            print("[yellow]⚠️  No location ID provided and none saved.[/yellow]")
            print("💡 Run '[cyan]python -m grom_scraper_cli.cli setup-location[/cyan]' to set up your location first.")
            print("   Or provide --location-id manually.")
            raise typer.Exit(code=1)

    if show:
        print(f"[bold cyan]Query:[/bold cyan] {query}")
        print(f"[bold cyan]Headless:[/bold cyan] {headless}")
        print(f"[bold cyan]Storage state:[/bold cyan] {storage_state}")
        if location_id:
            print(f"[bold cyan]Location ID:[/bold cyan] {location_id}")
        if zip_code:
            print(f"[bold cyan]ZIP (deprecated):[/bold cyan] {zip_code}")
        print(f"[bold cyan]Radius (km):[/bold cyan] {radius_km}")

    # Prompt for credentials if not provided
    if not fb_email:
        fb_email = typer.prompt("Facebook email")
    if not fb_password:
        fb_password = typer.prompt("Facebook password", hide_input=True)

    print("[bold blue]Checking Facebook login status...[/bold blue]")
    
    scraper = FacebookMarketplaceScraper(
        headless=headless,
        storage_state_path=Path(storage_state),
        show=show,
    )

    try:
        # Always ensure we're logged in before searching
        login_result = scraper.ensure_login_with_feedback(email=fb_email, password=fb_password)
        if not login_result:
            print("[red]❌ Login failed. Cannot proceed without valid Facebook authentication.[/red]")
            print("[yellow]💡 Tips:[/yellow]")
            print("   • Check your email/password are correct")
            print("   • If you got a device verification request, make sure you approved it")
            print("   • For 2FA codes, try running with --no-headless")
            print("   • Wait a few minutes and try again if Facebook is rate-limiting")
            raise typer.Exit(code=1)
        
        print("[green]✅ Successfully logged in to Facebook[/green]")
        print(f"[bold blue]Searching for '{query}' in location: {location_id}...[/bold blue]")
        
        items = scraper.search(query=query, limit=limit, zip_code=zip_code, location_id=location_id, radius_km=radius_km, strict_local=strict_local, timeout_minutes=timeout_minutes)
        
        if items:
            print(f"[green]Found {len(items)} verified listings:[/green]")
            for it in items:
                year_txt = str(it.year) if it.year else "-"
                price_txt = it.price or "-"
                print(f"{year_txt} | {price_txt} | {it.url}")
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
