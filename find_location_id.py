#!/usr/bin/env python3

from grom_scraper_cli.fb import FacebookMarketplaceScraper
import time

def find_location_id():
    print("🔍 Finding valid location ID for your area...")
    
    scraper = FacebookMarketplaceScraper(headless=False, show=True)  # Use headed mode
    
    try:
        scraper._launch()
        if scraper._page is None:
            scraper._page = scraper._context.new_page()
        
        print("🌐 Opening Facebook Marketplace...")
        scraper._page.goto("https://www.facebook.com/marketplace/", wait_until="domcontentloaded")
        
        print("📍 Please manually set your location in the browser:")
        print("   1. Look for a location selector/filter on the page")
        print("   2. Click it and set your location to Portland/Vancouver area")
        print("   3. After setting location, press Enter here...")
        
        input()
        
        # Check the current URL
        current_url = scraper._page.url
        print(f"Current URL: {current_url}")
        
        # Try to extract location ID from URL
        if "/marketplace/" in current_url:
            parts = current_url.split("/marketplace/")[1]
            if "/" in parts:
                location_part = parts.split("/")[0]
                if location_part and location_part != "category":
                    print(f"✅ Found location ID: {location_part}")
                    
                    # Test it with a search
                    test_url = f"https://www.facebook.com/marketplace/{location_part}/search/?query=motorcycle"
                    print(f"🧪 Testing with: {test_url}")
                    scraper._page.goto(test_url, wait_until="domcontentloaded")
                    final_url = scraper._page.url
                    print(f"Final URL: {final_url}")
                    
                    if location_part in final_url:
                        print(f"🎉 SUCCESS! Use this location ID: {location_part}")
                        
                        # Save it to a file
                        with open(".auth/location_id.txt", "w") as f:
                            f.write(location_part)
                        print(f"💾 Saved to .auth/location_id.txt")
                    else:
                        print("❌ Location ID was redirected, try a different approach")
                else:
                    print("❌ No valid location ID found in URL")
            else:
                print("❌ URL format not as expected")
        else:
            print("❌ Not on marketplace page")
            
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        print("🔄 Keeping browser open for 30 seconds so you can see the results...")
        time.sleep(30)
        scraper.close()

if __name__ == "__main__":
    find_location_id()