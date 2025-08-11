# GROM Scraper CLI

Modular command-line tool to search multiple marketplace sites for listings (e.g., "Honda Grom"). Currently supports Facebook Marketplace with a pluggable architecture for adding more sites.

**Important:** Automating marketplace sites may violate their Terms of Service. Use at your own risk. Prefer using dedicated test accounts. Expect login challenges and 2FA.

## Setup

1. Create a virtual environment and install dependencies:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install playwright typer python-dotenv rich
python -m playwright install chromium
```

2. Create a `.env` file:

```
cp .env.example .env
# edit .env to set FB_EMAIL and FB_PASSWORD
```

## Usage

### Available Sites

List supported marketplace sites:
```bash
python -m grom_scraper_cli.cli list-sites
```

Currently supported:
- **facebook** - Facebook Marketplace
- **fb** - Alias for Facebook

### First-time Setup

1. **Set up your location** (required for accurate local results):
```bash
python -m grom_scraper_cli.cli setup-location --site facebook
```
This will:
- Open a browser for you to log into the marketplace
- Guide you through setting your preferred location
- Save the location ID for future searches

2. **Verify your location**:
```bash
python -m grom_scraper_cli.cli show-location --site facebook
```

### Searching

Search for Honda Grom listings on Facebook Marketplace:
```bash
python -m grom_scraper_cli.cli search "honda grom" --site facebook --limit 30 --show
```

The system will automatically use your saved location. You can also override it:
```bash
python -m grom_scraper_cli.cli search "honda grom" --site facebook --location-id YOUR_LOCATION_ID --limit 30 --show
```

Search multiple sites (when more are added):
```bash
python -m grom_scraper_cli.cli search "honda grom" --site facebook --limit 30
python -m grom_scraper_cli.cli search "honda grom" --site craigslist --limit 30
```

### Options

**Site Selection:**
- `--site`: Marketplace site to search (default: facebook)

**Location:**
- `--location-id`: Override the saved location ID
- `--radius-km`: Search radius in kilometers (default 80)

**Search:**
- `--limit`: Maximum number of results (default 20)
- `--timeout-minutes`: Maximum search time (default 10)
- `--strict-local`: Require location verification (default True)

**Authentication:**
- `--email` and `--password`: Site credentials (or set FB_EMAIL/FB_PASSWORD environment variables)
- `--headless / --no-headless`: Run browser with/without UI (default headless)

**Debug:**
- `--show`: Show detailed status information

The tool prints one line per listing as:

YEAR | PRICE | URL [SITE]

Example:

```
2018 | $3,500 | https://www.facebook.com/marketplace/item/1133828528562383/ [Facebook]
```

### Commands

- `list-sites`: Show available marketplace sites
- `setup-location`: Interactive location setup (required first step)
- `show-location`: Display your current saved location
- `search`: Search for listings
- `resolve-location`: Manual location capture (advanced)
- `autoresolve-location`: Automatic location detection (experimental)

Pipe to a file if needed:

```
python -m grom_scraper_cli.cli search "honda grom" --site facebook --location-id portland-or --limit 50 > grom_urls.txt
```

Notes:
- Price/year are best-effort. If they're not visible in the grid, the tool briefly opens each listing to extract details (slightly slower).

## Architecture

The scraper uses a modular architecture that makes it easy to add new marketplace sites:

```
grom_scraper_cli/
├── core/                    # Core framework
│   ├── models.py           # Common data models
│   ├── base_scraper.py     # Abstract base scraper
│   ├── factory.py          # Scraper registry/factory
│   └── config.py           # Configuration management
├── scrapers/               # Site-specific scrapers
│   ├── facebook.py         # Facebook Marketplace
│   └── template.py         # Template for new scrapers
└── cli.py                  # Command-line interface
```

### Adding New Sites

To add support for a new marketplace:

1. Copy `scrapers/template.py` to a new file (e.g., `scrapers/craigslist.py`)
2. Implement the abstract methods in your scraper class
3. Register the scraper in `core/factory.py`
4. Add imports to `scrapers/__init__.py`

See `scrapers/template.py` for detailed implementation guidance.

## Notes
- Marketplace sites frequently change UI and anti-automation measures. If programmatic login fails, complete login manually in the opened browser window.
- On first successful login, an authenticated storage state is saved and reused so you don't have to log in again.
- Each site has its own storage state and configuration files in `.auth/`
- This project is for personal/educational use.
