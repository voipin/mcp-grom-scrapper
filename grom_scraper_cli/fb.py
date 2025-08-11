from __future__ import annotations

import sys
import time
import re
from dataclasses import dataclass
from urllib.parse import quote_plus
import math
from pathlib import Path
from typing import Iterable, List, Optional, Set, Dict, Tuple
import json
import urllib.request

from playwright.sync_api import Playwright, sync_playwright, Browser, BrowserContext, Page


@dataclass
class Listing:
    url: str
    price: Optional[str] = None
    year: Optional[int] = None


@dataclass
class FacebookMarketplaceScraper:
    headless: bool = True
    storage_state_path: Path = Path(".auth/facebook.json")
    show: bool = False

    _playwright: Optional[Playwright] = None
    _browser: Optional[Browser] = None
    _context: Optional[BrowserContext] = None
    _page: Optional[Page] = None
    _geo: Optional[Tuple[float, float]] = None

    def _launch(self) -> None:
        if self._playwright is None:
            self._playwright = sync_playwright().start()
        # Use Chromium for best compatibility
        self._browser = self._playwright.chromium.launch(headless=self.headless, args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-sandbox",
        ])
        # If storage state exists, use it; else create a fresh context
        storage_state = str(self.storage_state_path) if self.storage_state_path.exists() else None
        geo_kwargs = {}
        if self._geo is not None:
            geo_kwargs = {
                "geolocation": {"latitude": self._geo[0], "longitude": self._geo[1]},
                "permissions": ["geolocation"],
            }
        self._context = self._browser.new_context(
            storage_state=storage_state,
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            **geo_kwargs,
        )
        self._page = self._context.new_page()

    def _zip_info(self, zip_code: str) -> Optional[Tuple[str, str, str, float, float]]:
        try:
            with urllib.request.urlopen(f"https://api.zippopotam.us/us/{zip_code}", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                places = data.get("places") or []
                if places:
                    city = places[0].get("place name")
                    state_abbr = places[0].get("state abbreviation")
                    state_full = places[0].get("state")
                    lat = float(places[0].get("latitude"))
                    lon = float(places[0].get("longitude"))
                    if city and state_abbr and state_full:
                        return city, state_abbr, state_full, lat, lon
        except Exception:
            return None
        return None

    def _city_state_to_latlon(self, city: str, state: str) -> Optional[Tuple[float, float]]:
        try:
            st_abbr = state.upper() if len(state) <= 3 else state[:2].upper()
            with urllib.request.urlopen(
                f"https://api.zippopotam.us/us/{st_abbr}/{urllib.parse.quote(city)}",
                timeout=5,
            ) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                places = data.get("places") or []
                if places:
                    lat = float(places[0].get("latitude"))
                    lon = float(places[0].get("longitude"))
                    return (lat, lon)
        except Exception:
            return None
        return None

    def _resolve_location_id(self, zip_code: str, radius_km: int) -> Optional[str]:
        assert self._page is not None
        try:
            print(f"STATUS: resolving location {zip_code}")
            # First try converting ZIP to city-state slug (and lat/lon)
            zi = self._zip_info(zip_code)
            if zi:
                city, state_abbr, state_full, lat, lon = zi
                slug_candidates = [
                    city.lower().replace(" ", "-") + "-" + state_abbr.lower(),
                    city.lower().replace(" ", "-") + "-" + state_full.lower().replace(" ", "-"),
                ]
                print(f"STATUS: zip {zip_code} -> {slug_candidates[0]} ({lat},{lon})")
                # Prefer using lat/lon parameters; some slugs redirect incorrectly
                self._page.goto(
                    f"https://www.facebook.com/marketplace/search/?latitude={lat}&longitude={lon}",
                    wait_until="domcontentloaded",
                )
                time.sleep(0.5)
                # Try also probing slug candidates to extract a location segment
                for slug in slug_candidates:
                    test_url = f"https://www.facebook.com/marketplace/{slug}/search/"
                    try:
                        self._page.goto(test_url, wait_until="domcontentloaded")
                        time.sleep(0.8)
                        if "/marketplace/" in self._page.url and "/search" in self._page.url:
                            seg = self._page.url.split("/marketplace/")[1].split("/search")[0].strip("/")
                            if seg and seg != "category":
                                return seg
                    except Exception:
                        pass
                # Fallback: use the first slug directly if we couldn't extract a different segment
                return slug_candidates[0]
            # Fallback: Navigate to generic search and try clicking the location control
            time.sleep(1.0)
            self._dismiss_consents(self._page)
            # Try multiple strategies to open the location picker
            tried = False
            for sel in [
                "button[aria-label*='Location']",
                "button:has-text('Location')",
                "[role=button]:has-text('Location')",
                "div[role=button]:has-text('Location')",
                "span:has-text('Location')",
            ]:
                try:
                    if self._page.is_visible(sel, timeout=1500):
                        self._page.click(sel)
                        tried = True
                        break
                except Exception:
                    pass
            if not tried:
                # sometimes there is a pin icon to change location
                for sel in [
                    "[data-ssrb='true'] div[role=button] svg[aria-label*='Location']",
                ]:
                    try:
                        if self._page.is_visible(sel, timeout=1500):
                            self._page.click(sel)
                            tried = True
                            break
                    except Exception:
                        pass
            # Focus the location input
            input_sel_candidates = [
                "input[placeholder*='city']",
                "input[placeholder*='City']",
                "input[placeholder*='ZIP']",
                "input[placeholder*='Zip']",
                "input[type='search']",
                "input[type='text']",
            ]
            found_input = False
            for isel in input_sel_candidates:
                try:
                    if self._page.is_visible(isel, timeout=1500):
                        self._page.fill(isel, zip_code)
                        found_input = True
                        break
                except Exception:
                    pass
            if not found_input:
                return None
            time.sleep(1.0)
            # Select the first suggestion
            try:
                self._page.keyboard.press("ArrowDown")
                self._page.keyboard.press("Enter")
            except Exception:
                pass
            time.sleep(1.0)
            # Attempt to apply radius if possible (best effort)
            # Many times the radius slider isn't easily scriptable; rely on URL param fallback
            # Read current URL and extract location segment between /marketplace/ and /search
            current = self._page.url
            if "/marketplace/" in current and "/search" in current:
                segment = current.split("/marketplace/")[1].split("/search")[0].strip("/")
                if segment and not segment.startswith("search"):
                    # segment is often a long numeric ID
                    return segment
        except Exception:
            return None
        return None
    def ensure_login(self, email: Optional[str], password: Optional[str], interactive: bool = True) -> None:
        """Ensure we are logged in. Reuse storage_state when available.

        If no storage state exists yet, attempt programmatic login with provided
        credentials. If credentials are missing or if 2FA / checkpoint intervenes,
        optionally fall back to interactive login (headed) where user completes login.
        The resulting storage state is saved for reuse.
        """
        # If we already have a context started and storage is loaded, assume logged in
        self._launch()

        if self.storage_state_path.exists():
            # Verify that we can access Marketplace; if not, we may need to re-auth
            if self.show:
                print(f"[debug] Using existing storage state: {self.storage_state_path}")
            if self._page is None:
                self._page = self._context.new_page()  # type: ignore
            self._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded")
            # If redirected to login, proceed to login flow
            if "login" not in self._page.url:
                return
            # otherwise continue to login

        # No valid storage state or redirected to login; try login
        if self._page is None:
            self._page = self._context.new_page()  # type: ignore

        self._page.goto("https://www.facebook.com/login", wait_until="load")
        # Give time for potential cookie consent banners
        self._dismiss_consents(self._page)

        programmatic_attempted = False
        if email and password:
            programmatic_attempted = True
            try:
                self._page.fill("#email", email, timeout=10000)
                self._page.fill("#pass", password, timeout=10000)
                self._page.click("button[name=login]")
                # Wait for navigation or challenge
                self._page.wait_for_load_state("networkidle", timeout=30000)
                time.sleep(2)
            except Exception:
                # ignore and try interactive if enabled
                pass

        # Check if logged in by trying to access marketplace
        try:
            self._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded")
            if "login" not in self._page.url:
                # Save storage state
                self.storage_state_path.parent.mkdir(parents=True, exist_ok=True)
                self._context.storage_state(path=str(self.storage_state_path))  # type: ignore
                if self.show:
                    print(f"[debug] Logged in. Storage state saved to {self.storage_state_path}")
                return
        except Exception:
            pass

        if interactive:
            if not programmatic_attempted and self.show:
                print("[yellow]No credentials provided. Falling back to interactive login...[/yellow]")
            elif self.show:
                print("[yellow]Programmatic login did not complete. Falling back to interactive login...[/yellow]")
            # Ensure headed mode in interactive
            if self.headless:
                print("[yellow]Interactive login requested but running headless. Proceeding anyway; you may need to rerun with --no-headless[/yellow]")
            # Navigate to login and allow user to complete
            self._page.goto("https://www.facebook.com/login", wait_until="load")
            self._dismiss_consents(self._page)
            print("Please complete Facebook login in the opened browser window. Press Enter here when done...")
            try:
                input()
            except EOFError:
                # Non-interactive terminal; continue
                pass
            # Verify login
            self._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded")
            if "login" in self._page.url:
                raise RuntimeError("Login not completed. Cannot access Marketplace.")
            self.storage_state_path.parent.mkdir(parents=True, exist_ok=True)
            self._context.storage_state(path=str(self.storage_state_path))  # type: ignore
            if self.show:
                print(f"[debug] Logged in (interactive). Storage state saved to {self.storage_state_path}")
        else:
            raise RuntimeError("Not logged in and interactive mode disabled. Provide FB_EMAIL/FB_PASSWORD or enable --interactive.")

    def _dismiss_consents(self, page: Page) -> None:
        # Try to dismiss cookie consent banners commonly shown by Facebook in EU/US
        selectors = [
            "button:has-text('Allow all cookies')",
            "button:has-text('Only allow essential cookies')",
            "button:has-text('Accept all')",
            "button:has-text('Accept essential and optional cookies')",
        ]
        for sel in selectors:
            try:
                if page.is_visible(sel, timeout=2000):
                    page.click(sel)
                    time.sleep(1)
                    break
            except Exception:
                pass

    def search(self, query: str, limit: int = 20, zip_code: Optional[str] = None, location_id: Optional[str] = None, radius_km: int = 80, strict_local: bool = True, timeout_minutes: int = 10) -> List[Listing]:
        if self._page is None:
            # If we have ZIP info, set desired geolocation before launching context
            if zip_code:
                zi0 = self._zip_info(zip_code)
                if zi0:
                    _, _, _, lat0, lon0 = zi0
                    self._geo = (lat0, lon0)
            elif location_id and not location_id.isdigit():
                # Try to parse slug like "portland-or" -> ("Portland", "OR")
                parts = location_id.split("-")
                if len(parts) >= 2 and len(parts[-1]) in (2, 3):
                    st = parts[-1].upper()
                    city = " ".join(parts[:-1]).replace("-", " ").title()
                    ge = self._city_state_to_latlon(city, st)
                    if ge:
                        self._geo = ge
            self._launch()
        assert self._page is not None

        # Build Marketplace search URL with optional location
        base = "https://www.facebook.com/marketplace/"
        path = "search/"
        loc_id: Optional[str] = None
        if location_id:
            loc_id = location_id
        elif zip_code:
            # Try to resolve a real Marketplace location ID for the given ZIP
            loc_id = self._resolve_location_id(zip_code, radius_km)
        if loc_id:
            path = f"{loc_id}/search/"
        params = f"query={quote_plus(query)}"
        # If we have center lat/lon, add them as hints
        latlon = None
        if self._geo is not None:
            lat, lon = self._geo
            latlon = (lat, lon)
            params += f"&latitude={lat}&longitude={lon}"
        elif zip_code:
            zi2 = self._zip_info(zip_code)
            if zi2:
                _, _, _, lat, lon = zi2
                latlon = (lat, lon)
                params += f"&latitude={lat}&longitude={lon}"
        elif location_id and not location_id.isdigit():
            # Try to parse slug like "vancouver-wa" -> ("Vancouver", "WA") for verification
            parts = location_id.split("-")
            if len(parts) >= 2 and len(parts[-1]) in (2, 3):
                st = parts[-1].upper()
                city = " ".join(parts[:-1]).replace("-", " ").title()
                ge = self._city_state_to_latlon(city, st)
                if ge:
                    latlon = ge
                    # Don't add to params since we're using location_id in URL
        if radius_km:
            params += f"&radius_km={int(radius_km)}"
        search_url = f"{base}{path}?{params}"
        print(f"STATUS: accessing search {search_url}")
        self._page.goto(search_url, wait_until="domcontentloaded")
        time.sleep(2)
        
        # Debug: Check what URL we actually ended up at
        actual_url = self._page.url
        print(f"STATUS: actual URL after navigation: {actual_url}")
        
        # Debug: Check if there's any location indicator on the page
        try:
            location_elements = self._page.query_selector_all("text=/Portland|Vancouver|Oregon|Washington/i")
            if location_elements:
                print(f"STATUS: found {len(location_elements)} location references on page")
            else:
                print("STATUS: no local location references found on page")
        except Exception:
            pass

        # Collect listing URLs and details
        items: Dict[str, Listing] = {}
        last_count = 0
        idle_rounds = 0

        year_pat = re.compile(r"\b(19\d{2}|20\d{2})\b")
        def plausible_year(y: int) -> bool:
            return 1990 <= y <= 2100

        def extract() -> Iterable[Listing]:
            anchors = self._page.query_selector_all("a[href^='/marketplace/item/']")
            for a in anchors:
                href = a.get_attribute("href")
                if not href:
                    continue
                # Normalize to full URL
                if href.startswith("/"):
                    full = "https://www.facebook.com" + href
                else:
                    full = href
                # Remove query params/fragments to canonicalize
                full = full.split("?")[0].split("#")[0]
                if full in items:
                    continue
                print(f"STATUS: found {full}")
                # Try to get text content to parse price and year
                price = None
                year_val: Optional[int] = None
                
                # Debug: Try to extract location from the listing card
                try:
                    card_text = a.inner_text(timeout=2000)
                    # Look for location patterns in the card
                    loc_match = re.search(r"([A-Z][a-zA-Z\s]+),\s*([A-Z]{2})", card_text)
                    if loc_match:
                        print(f"STATUS: listing location: {loc_match.group(1)}, {loc_match.group(2)}")
                except Exception:
                    pass
                try:
                    # Try a more targeted lookup for price within the card
                    p_el = a.query_selector("span:has-text('$'), span:has-text('Free'), span:has-text('FREE'), span:has-text('free')")
                    if p_el:
                        price = p_el.inner_text(timeout=1000).strip()
                    # Fallback: inspect anchor text
                    txt = a.inner_text(timeout=2000)
                    if not price:
                        m = re.search(r"(\$[\d,]+|Free|FREE|free)", txt)
                        if m:
                            price = m.group(1)
                    # Year: plausible 4-digit year in the visible text
                    ym = year_pat.search(txt)
                    if ym:
                        y = int(ym.group(1))
                        if plausible_year(y):
                            year_val = y
                except Exception:
                    pass
                yield Listing(url=full, price=price, year=year_val)

        verified: Dict[str, Listing] = {}
        # Incrementally scroll, enrich, and verify until we collect enough verified locals
        max_rounds = 30
        rounds = 0
        consecutive_no_progress = 0
        max_no_progress = 3
        start_time = time.time()
        timeout_seconds = timeout_minutes * 60
        try:
            p2 = self._context.new_page()  # type: ignore
            vpage = self._context.new_page()  # type: ignore
            while (len(verified) < limit and rounds < max_rounds and 
                   consecutive_no_progress < max_no_progress and 
                   time.time() - start_time < timeout_seconds):
                # Track progress to avoid infinite loops
                verified_before = len(verified)
                items_before = len(items)
                
                # Enrich missing fields for new items only
                new_urls = [u for u in list(items.keys()) if u not in verified]
                batch = [items[u] for u in new_urls]
                print(f"STATUS: round {rounds+1}, processing {len(batch)} new items, {len(verified)}/{limit} verified")
                
                for it in batch:
                    try:
                        print(f"STATUS: gathering {it.url}")
                        p2.goto(it.url, wait_until="domcontentloaded", timeout=10000)
                        time.sleep(0.5)
                        body_txt = p2.inner_text("body", timeout=5000)
                        if it.price is None:
                            try:
                                og_title = p2.eval_on_selector("meta[property='og:title']", "el => el.content")
                                if isinstance(og_title, str):
                                    pm = re.search(r"\$[\d,]+", og_title)
                                    if pm:
                                        it.price = pm.group(0)
                            except Exception:
                                pass
                        if it.price is None:
                            head_txt = body_txt[:2000]
                            pm2 = re.search(r"\$[\d,]+", head_txt)
                            if pm2:
                                it.price = pm2.group(0)
                            else:
                                fm = re.search(r"\bFree\b", head_txt, re.IGNORECASE)
                                if fm:
                                    it.price = fm.group(0)
                        if it.year is None:
                            yrs: Optional[int] = None
                            try:
                                heads = p2.locator("h1,h2,[role='heading']").all_text_contents()
                                candidates = [t for t in heads if re.search(r"Honda|Grom", t, re.IGNORECASE)] or heads
                                joined = "\n".join(candidates)
                                ym = year_pat.search(joined)
                                if ym:
                                    y = int(ym.group(1))
                                    if plausible_year(y):
                                        yrs = y
                            except Exception:
                                pass
                            if yrs is None:
                                ym2 = year_pat.search(body_txt)
                                if ym2:
                                    y2 = int(ym2.group(1))
                                    if plausible_year(y2):
                                        yrs = y2
                            it.year = yrs
                        # Verify
                        def haversine_km(a: Tuple[float, float], b: Tuple[float, float]) -> float:
                            R = 6371.0
                            lat1, lon1 = map(math.radians, a)
                            lat2, lon2 = map(math.radians, b)
                            dlat = lat2 - lat1
                            dlon = lon2 - lon1
                            h = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
                            return 2 * R * math.asin(math.sqrt(h))
                        def geocode_city_state(city_state: str) -> Optional[Tuple[float, float]]:
                            try:
                                parts = [p.strip() for p in city_state.split(",")]
                                if len(parts) >= 2:
                                    city = parts[0]
                                    st = parts[1].split()[0]
                                    res = self._city_state_to_latlon(city, st)
                                    if res:
                                        return res
                            except Exception:
                                return None
                            return None
                        def verify_here(url: str) -> bool:
                            try:
                                print(f"STATUS: verifying {url}")
                                vpage.goto(url, wait_until="domcontentloaded", timeout=10000)
                                time.sleep(0.4)
                                body = vpage.inner_text("body", timeout=5000)
                                if re.search(r"content isn'?t available|content is not available|not available right now", body, re.IGNORECASE):
                                    print(f"STATUS: invalid {url}")
                                    return False
                                if "marketplace/item" not in vpage.url:
                                    print(f"STATUS: invalid {url}")
                                    return False
                                # Verify this is actually a Honda Grom
                                if not re.search(r"\b(honda|grom)\b", body, re.IGNORECASE):
                                    print(f"STATUS: invalid {url} (not Honda/Grom)")
                                    return False
                                if latlon is not None:
                                    loc_text = None
                                    for sel in [
                                        "div:has-text('Seller's location') + div",
                                        "span:has-text('Seller's location')",
                                        "div:has-text('Location') + div",
                                    ]:
                                        try:
                                            if vpage.is_visible(sel, timeout=2000):
                                                loc_text = vpage.inner_text(sel, timeout=2000)
                                                break
                                        except Exception:
                                            pass
                                    if not loc_text:
                                        mloc = re.search(r"([A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)*),\s*([A-Z]{2})", body)
                                        if mloc:
                                            loc_text = f"{mloc.group(1)}, {mloc.group(2)}"
                                    if loc_text:
                                        geo = geocode_city_state(loc_text)
                                        if geo:
                                            dist = haversine_km(latlon, geo)
                                            print(f"STATUS: location {loc_text} -> {dist:.1f}km from center")
                                            if dist > radius_km * 1.5:
                                                print(f"STATUS: invalid {url} (distance {dist:.1f}km)")
                                                return False
                                    elif strict_local:
                                        print(f"STATUS: invalid {url} (unknown location)")
                                        return False
                                    else:
                                        print(f"STATUS: ok {url} (location unknown, strict_local=False)")
                                        return True
                                else:
                                    print(f"STATUS: ok {url} (location verified)")
                                    return True
                                print(f"STATUS: ok {url} (no location check)")
                                return True
                            except Exception:
                                print(f"STATUS: invalid {url}")
                                return False
                        if verify_here(it.url):
                            verified[it.url] = it
                            if len(verified) >= limit:
                                break
                    except Exception as e:
                        print(f"STATUS: error processing {it.url}: {e}")
                        continue
                
                if len(verified) >= limit:
                    break
                
                # Scroll to load more and extract again
                try:
                    self._page.mouse.wheel(0, 2500)
                    time.sleep(1.0)
                    for it in extract():
                        items[it.url] = it
                except Exception as e:
                    print(f"STATUS: error scrolling/extracting: {e}")
                
                # Check for progress
                verified_after = len(verified)
                items_after = len(items)
                if verified_after == verified_before and items_after == items_before:
                    consecutive_no_progress += 1
                    print(f"STATUS: no progress in round {rounds+1} ({consecutive_no_progress}/{max_no_progress})")
                else:
                    consecutive_no_progress = 0
                
                rounds += 1
            
            # Log final status
            elapsed = time.time() - start_time
            print(f"STATUS: completed search - {len(verified)} verified items in {rounds} rounds ({elapsed:.1f}s)")
        finally:
            try:
                p2.close()
            except Exception:
                pass
            try:
                vpage.close()
            except Exception:
                pass
        return list(verified.values())

    def ensure_login_with_feedback(self, email: str, password: str) -> bool:
        """Ensure we are logged in with clear user feedback about the process.
        
        Returns True if successfully logged in, False otherwise.
        """
        self._launch()
        
        # Check if we already have a valid session
        if self.storage_state_path.exists():
            print("🔍 Checking existing session...")
            if self._page is None:
                self._page = self._context.new_page()  # type: ignore
            
            try:
                self._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded", timeout=15000)
                if "login" not in self._page.url:
                    print("✅ Existing session is valid")
                    return True
                else:
                    print("⚠️  Existing session expired, need to re-authenticate")
            except Exception:
                print("⚠️  Could not verify existing session, need to re-authenticate")
        else:
            print("📝 No existing session found, logging in...")

        # Attempt login
        if self._page is None:
            self._page = self._context.new_page()  # type: ignore

        try:
            print("🌐 Navigating to Facebook login...")
            self._page.goto("https://www.facebook.com/login", wait_until="load", timeout=15000)
            self._dismiss_consents(self._page)
            
            print("📧 Entering credentials...")
            self._page.fill("#email", email, timeout=10000)
            self._page.fill("#pass", password, timeout=10000)
            
            print("🔐 Submitting login form...")
            self._page.click("button[name=login]")
            
            # Wait for response
            print("⏳ Waiting for login response...")
            self._page.wait_for_load_state("networkidle", timeout=30000)
            time.sleep(2)
            
            # Check the result
            current_url = self._page.url
            page_content = self._page.content()
            
            # Check for various login states
            if "checkpoint" in current_url or "checkpoint" in page_content.lower():
                print("🔒 Security checkpoint detected")
                
                # Check what type of checkpoint this is
                if "device" in page_content.lower() or "another device" in page_content.lower() or "permit" in page_content.lower():
                    print("📱 Facebook is asking to permit login from this device")
                    print("✅ Please check your phone/email and approve the login request")
                    print("📧 Look for a notification like 'Permit login from another machine'")
                elif "code" in page_content.lower() or "authentication" in page_content.lower():
                    print("🔐 Two-factor authentication code required")
                    if self.headless:
                        print("⚠️  2FA code entry requires browser interaction - you may need to run with --no-headless")
                        return False
                else:
                    print("🔍 Security verification required")
                
                print("⏳ After approving/completing verification, press Enter to continue...")
                try:
                    input()
                except EOFError:
                    print("⚠️  No input available - assuming verification completed")
                
                # Wait a moment for the approval to take effect
                print("⏳ Waiting for approval to take effect...")
                time.sleep(3)
                
                # Try multiple times to check if verification succeeded
                for attempt in range(3):
                    try:
                        print(f"🔄 Checking verification status (attempt {attempt + 1}/3)...")
                        self._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded", timeout=15000)
                        current_url = self._page.url
                        
                        if "login" not in current_url and "checkpoint" not in current_url:
                            print("✅ Device verification successful!")
                            # Save the session
                            self.storage_state_path.parent.mkdir(parents=True, exist_ok=True)
                            self._context.storage_state(path=str(self.storage_state_path))  # type: ignore
                            return True
                        elif "checkpoint" in current_url:
                            if attempt < 2:  # Not the last attempt
                                print("⏳ Still waiting for approval... checking again in 5 seconds")
                                time.sleep(5)
                            else:
                                print("❌ Verification still pending after 3 attempts")
                                print("💡 You may need to check your phone/email again and approve the request")
                                return False
                        else:
                            print("❌ Redirected back to login - verification may have failed")
                            return False
                            
                    except Exception as e:
                        if attempt < 2:
                            print(f"⚠️  Error checking status (attempt {attempt + 1}): {e}")
                            time.sleep(3)
                        else:
                            print(f"❌ Error checking verification status: {e}")
                            return False
                
                return False
            elif "login" in current_url:
                if "error" in page_content.lower() or "incorrect" in page_content.lower():
                    print("❌ Login failed - incorrect email or password")
                    return False
                else:
                    print("❌ Login failed - unknown reason")
                    return False
            
            # Verify we can access marketplace
            print("🏪 Verifying marketplace access...")
            self._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded", timeout=15000)
            
            if "login" in self._page.url:
                print("❌ Cannot access marketplace - login verification failed")
                return False
            
            # Save the successful session
            print("💾 Saving session for future use...")
            self.storage_state_path.parent.mkdir(parents=True, exist_ok=True)
            self._context.storage_state(path=str(self.storage_state_path))  # type: ignore
            
            return True
            
        except Exception as e:
            print(f"❌ Login failed with error: {e}")
            return False

    def capture_location_with_guidance(self) -> Optional[str]:
        """Interactive location capture with step-by-step guidance."""
        if self._page is None:
            self._launch()
        assert self._page is not None
        
        try:
            print("🌐 Opening Facebook Marketplace...")
            self._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded")
            self._dismiss_consents(self._page)
            
            print()
            print("📍 [bold]LOCATION SETUP INSTRUCTIONS:[/bold]")
            print("   1. Look for location controls on the page (usually near the top)")
            print("   2. Click on the current location or location filter")
            print("   3. Enter your city/ZIP (e.g., 'Portland, OR' or '98665')")
            print("   4. Select your preferred location from the suggestions")
            print("   5. The page should refresh with local results")
            print("   6. Press Enter here when you see local listings")
            print()
            print("🔍 Current URL: " + self._page.url)
            print()
            print("⏳ [yellow]Waiting for you to set location... Press Enter when done.[/yellow]")
            
            input()
            
            # Capture the current URL
            current_url = self._page.url
            print(f"📋 Captured URL: {current_url}")
            
            # Extract location ID
            if "/marketplace/" in current_url:
                parts = current_url.split("/marketplace/")[1]
                if "/" in parts:
                    location_part = parts.split("/")[0]
                    if location_part and location_part not in ["category", "search"]:
                        print(f"✅ Extracted location ID: {location_part}")
                        
                        # Validate by testing a search
                        print("🧪 Validating location ID...")
                        test_url = f"https://www.facebook.com/marketplace/{location_part}/search/?query=motorcycle"
                        self._page.goto(test_url, wait_until="domcontentloaded")
                        final_url = self._page.url
                        
                        if location_part in final_url:
                            print("✅ Location ID validated successfully!")
                            return location_part
                        else:
                            print(f"⚠️  Location ID validation failed. Final URL: {final_url}")
                            return None
                    else:
                        print(f"❌ Invalid location part: {location_part}")
                        return None
                else:
                    print("❌ URL format not recognized")
                    return None
            else:
                print("❌ Not on marketplace page")
                return None
                
        except Exception as e:
            print(f"❌ Error during location capture: {e}")
            return None

    def capture_location_segment(self) -> Optional[str]:
        # Open UI to let user set location manually, then capture the location path segment
        if self._page is None:
            self._launch()
        assert self._page is not None
        print("STATUS: open browser and set desired location in the Marketplace UI, then return here and press Enter")
        try:
            self._page.goto("https://www.facebook.com/marketplace/search/", wait_until="domcontentloaded")
            self._dismiss_consents(self._page)
            input()
        except Exception:
            pass
        current = self._page.url
        if "/marketplace/" in current and "/search" in current:
            segment = current.split("/marketplace/")[1].split("/search")[0].strip("/")
            if segment and not segment.startswith("search"):
                print(f"STATUS: captured location segment: {segment}")
                return segment
        print("STATUS: could not capture a location segment")
        return None

    def auto_resolve_location_segment(self, query: str, headed: bool = True, timeout_ms: int = 15000) -> Optional[str]:
        # Programmatically set Marketplace location to the given query (zip/city), capture path segment
        if self._playwright is None:
            self._playwright = sync_playwright().start()
        # Force headed for reliability unless explicitly headless
        self._browser = self._playwright.chromium.launch(headless=not headed, args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-sandbox",
        ])
        self._context = self._browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        self._page = self._context.new_page()
        p = self._page
        try:
            print(f"STATUS: auto-resolving location '{query}'")
            p.goto("https://www.facebook.com/marketplace/search/", wait_until="domcontentloaded", timeout=timeout_ms)
            time.sleep(2)
            self._dismiss_consents(p)
            time.sleep(1)
            
            # Try multiple strategies to open the location picker
            opened = False
            
            # Strategy 1: Look for location button/text
            location_selectors = [
                "button[aria-label*='Location']",
                "button[aria-label*='location']", 
                "[role=button]:has-text('Location')",
                "[role=button]:has-text('location')",
                "span:has-text('Location')",
                "div[role=button]:has-text('Location')",
                "div:has-text('Location')",
                "[data-testid*='location']",
            ]
            
            for sel in location_selectors:
                try:
                    if p.is_visible(sel, timeout=3000):
                        print(f"STATUS: clicking location selector: {sel}")
                        p.click(sel, timeout=3000)
                        time.sleep(1)
                        opened = True
                        break
                except Exception as e:
                    print(f"STATUS: failed to click {sel}: {e}")
                    continue
            
            # Strategy 2: Try to find and click any existing location text
            if not opened:
                try:
                    # Look for any text that might be a location
                    location_texts = p.locator("text=/\\w+,\\s*\\w+/").all()  # City, State pattern
                    for loc in location_texts[:3]:  # Try first 3 matches
                        try:
                            loc.click(timeout=2000)
                            time.sleep(1)
                            opened = True
                            break
                        except Exception:
                            continue
                except Exception:
                    pass
            
            # Strategy 3: Look for any input that might be location-related
            if not opened:
                try:
                    inputs = p.locator("input").all()
                    for inp in inputs[:5]:  # Try first 5 inputs
                        try:
                            inp.click(timeout=1000)
                            time.sleep(0.5)
                            # Check if this opened a location picker
                            if p.is_visible("input[placeholder*='Search'], input[placeholder*='ZIP'], input[placeholder*='City']", timeout=1000):
                                opened = True
                                break
                        except Exception:
                            continue
                except Exception:
                    pass
            
            if not opened:
                print("STATUS: could not open location picker with any strategy")
                return None
            
            # Now try to find and fill the location input
            input_selectors = [
                "input[placeholder*='Search']",
                "input[placeholder*='search']",
                "input[placeholder*='ZIP']",
                "input[placeholder*='zip']",
                "input[placeholder*='City']",
                "input[placeholder*='city']",
                "input[type='search']",
                "input[type='text']",
                "input:not([type])",  # inputs without type attribute
            ]
            
            entered = False
            for isel in input_selectors:
                try:
                    if p.is_visible(isel, timeout=2000):
                        print(f"STATUS: filling input: {isel}")
                        p.fill(isel, query, timeout=3000)
                        time.sleep(0.5)
                        entered = True
                        break
                except Exception as e:
                    print(f"STATUS: failed to fill {isel}: {e}")
                    continue
            
            if not entered:
                print("STATUS: could not find location input")
                return None
            
            # Try to select the first suggestion
            try:
                time.sleep(1)
                p.keyboard.press("ArrowDown")
                time.sleep(0.5)
                p.keyboard.press("Enter")
                time.sleep(2)
            except Exception as e:
                print(f"STATUS: error with keyboard navigation: {e}")
            
            # Attempt to read the updated URL with a location segment
            for attempt in range(15):  # Give more attempts
                try:
                    current = p.url
                    print(f"STATUS: checking URL (attempt {attempt+1}): {current}")
                    if "/marketplace/" in current and "/search" in current:
                        segment = current.split("/marketplace/")[1].split("/search")[0].strip("/")
                        if segment and not segment.startswith("search") and segment != "category":
                            print(f"STATUS: auto-resolved segment: {segment}")
                            return segment
                    time.sleep(1)
                except Exception as e:
                    print(f"STATUS: error checking URL: {e}")
                    time.sleep(1)
                    
        except Exception as e:
            print(f"STATUS: error in auto_resolve_location_segment: {e}")
            return None
        finally:
            try:
                self._context.close()
            except Exception:
                pass
            try:
                self._browser.close()
            except Exception:
                pass
        
        print("STATUS: could not resolve location segment")
        return None

    def close(self) -> None:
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
