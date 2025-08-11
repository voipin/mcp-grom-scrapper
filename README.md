# Grom Scraper CLI

Command-line tool to log in to Facebook Marketplace and return listing URLs for a search (e.g., "Honda Grom").

Important: Automating Facebook may violate their Terms of Service. Use at your own risk. Prefer using a dedicated test account. Expect login challenges and 2FA.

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

### First-time Setup

1. **Set up your location** (required for accurate local results):
```bash
python -m grom_scraper_cli.cli setup-location
```
This will:
- Open a browser for you to log into Facebook
- Guide you through setting your preferred location
- Save the location ID for future searches

2. **Verify your location**:
```bash
python -m grom_scraper_cli.cli show-location
```

### Searching

Search for Honda Grom listings:
```bash
python -m grom_scraper_cli.cli search "honda grom" --limit 30 --show
```

The system will automatically use your saved location. You can also override it:
```bash
python -m grom_scraper_cli.cli search "honda grom" --location-id YOUR_LOCATION_ID --limit 30 --show
```

### Options

**Location:**
- `--location-id`: Override the saved location ID
- `--radius-km`: Search radius in kilometers (default 80)

**Search:**
- `--limit`: Maximum number of results (default 20)
- `--timeout-minutes`: Maximum search time (default 10)
- `--strict-local`: Require location verification (default True)

**Authentication:**
- `--email` and `--password`: Facebook credentials (or set FB_EMAIL/FB_PASSWORD environment variables)
- `--headless / --no-headless`: Run browser with/without UI (default headless)

**Debug:**
- `--show`: Show detailed status information

The tool prints one line per listing as:

YEAR | PRICE | URL

Example:

```
2018 | $3,500 | https://www.facebook.com/marketplace/item/1133828528562383/
```

### Commands

- `setup-location`: Interactive location setup (required first step)
- `show-location`: Display your current saved location
- `search`: Search for listings
- `resolve-location`: Manual location capture (advanced)
- `autoresolve-location`: Automatic location detection (experimental)

Pipe to a file if needed:

```
python -m grom_scraper_cli.cli search "honda grom" --location-id portland-or --limit 50 > grom_urls.txt
```

Notes:
- Price/year are best-effort. If they’re not visible in the grid, the tool briefly opens each listing to extract details (slightly slower).

## Notes
- Facebook frequently changes UI and anti-automation measures. If programmatic login fails, use `--interactive` and complete login manually in the opened browser window.
- On first successful login, an authenticated storage state is saved and reused so you don't have to log in again.
- This project is for personal/educational use.
