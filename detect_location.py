#!/usr/bin/env python3

from grom_scraper_cli.fb import FacebookMarketplaceScraper
import re

def detect_location():
    """Try to detect the current location ID by analyzing marketplace behavior."""
    print("🔍 Detecting your Facebook Marketplace location...")
    
    scraper = FacebookMarketplaceScraper(headless=True, show=True)
    
    try:
        scraper._launch()
        if scraper._page is None:
            scraper._page = scraper._context.new_page()
        
        # Go to marketplace
        print("🌐 Accessing Facebook Marketplace...")
        scraper._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded")
        
        # Try a search and see where we end up
        print("🔍 Testing search to detect location...")
        scraper._page.goto("https://www.facebook.com/marketplace/search/?query=motorcycle", wait_until="domcontentloaded")
        
        current_url = scraper._page.url
        print(f"Search URL: {current_url}")
        
        # Try to extract location from URL
        if "/marketplace/" in current_url:
            parts = current_url.split("/marketplace/")[1]
            if "/" in parts:
                location_part = parts.split("/")[0]
                if location_part and location_part not in ["category", "search"]:
                    print(f"🎯 Detected location ID: {location_part}")
                    
                    # Test it
                    test_url = f"https://www.facebook.com/marketplace/{location_part}/search/?query=honda+grom"
                    print(f"🧪 Testing: {test_url}")
                    scraper._page.goto(test_url, wait_until="domcontentloaded")
                    final_url = scraper._page.url
                    
                    if location_part in final_url:
                        print(f"✅ Location ID validated: {location_part}")
                        
                        # Save it
                        with open(".auth/location_id.txt", "w") as f:
                            f.write(location_part)
                        print("💾 Saved to .auth/location_id.txt")
                        return location_part
                    else:
                        print(f"❌ Location ID not stable: {final_url}")
                else:
                    print(f"⚠️  Generic location detected: {location_part}")
            else:
                print("⚠️  No location segment in URL")
        
        # Try to find location in page content
        print("🔍 Searching page content for location clues...")
        try:
            page_content = scraper._page.content()
            
            # Look for location patterns
            location_patterns = [
                r'"location"[^}]*"name"[^"]*"([^"]+)"',
                r'location.*?([A-Z][a-z]+,\s*[A-Z]{2})',
                r'marketplace/([0-9]+)/',
            ]
            
            for pattern in location_patterns:
                matches = re.findall(pattern, page_content)
                if matches:
                    print(f"Found location clues: {matches[:3]}")
                    
        except Exception as e:
            print(f"Error analyzing content: {e}")
        
        return None
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return None
    finally:
        scraper.close()

if __name__ == "__main__":
    detect_location()