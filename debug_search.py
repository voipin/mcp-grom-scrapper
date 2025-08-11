#!/usr/bin/env python3

from grom_scraper_cli.fb import FacebookMarketplaceScraper
import sys

def debug_search():
    print("🔍 Starting debug search...")
    
    scraper = FacebookMarketplaceScraper(headless=True, show=True)
    
    try:
        # Check if we have a valid session
        scraper._launch()
        if scraper._page is None:
            scraper._page = scraper._context.new_page()
        
        # Test marketplace access
        print("📍 Testing marketplace access...")
        scraper._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded")
        print(f"Current URL: {scraper._page.url}")
        
        # Test search URL construction
        print("🔗 Testing search URL...")
        search_url = "https://www.facebook.com/marketplace/portland-or/search/?query=honda+grom&radius_km=30"
        print(f"Target URL: {search_url}")
        
        scraper._page.goto(search_url, wait_until="domcontentloaded")
        actual_url = scraper._page.url
        print(f"Actual URL: {actual_url}")
        
        # Check for listings
        print("📋 Checking for listings...")
        anchors = scraper._page.query_selector_all("a[href^='/marketplace/item/']")
        print(f"Found {len(anchors)} listing links")
        
        # Sample first few listings
        for i, anchor in enumerate(anchors[:3]):
            try:
                href = anchor.get_attribute("href")
                text = anchor.inner_text()
                print(f"Listing {i+1}: {href}")
                print(f"Text preview: {text[:100]}...")
                print("---")
            except Exception as e:
                print(f"Error reading listing {i+1}: {e}")
        
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        scraper.close()

if __name__ == "__main__":
    debug_search()