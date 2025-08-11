#!/usr/bin/env python3

from grom_scraper_cli.fb import FacebookMarketplaceScraper
import time

def find_location_by_name(location_name):
    """Try to find a location ID by searching for a specific location name."""
    print(f"🔍 Searching for location: {location_name}")
    
    scraper = FacebookMarketplaceScraper(headless=True, show=True)
    
    try:
        scraper._launch()
        if scraper._page is None:
            scraper._page = scraper._context.new_page()
        
        # Common location ID patterns to try
        location_variants = [
            location_name.lower().replace(" ", "").replace(",", ""),
            location_name.lower().replace(" ", "-").replace(",", ""),
            location_name.lower().split(",")[0].replace(" ", ""),
            location_name.lower().split(",")[0].replace(" ", "-"),
        ]
        
        if "," in location_name:
            city, state = location_name.split(",", 1)
            city = city.strip()
            state = state.strip()
            location_variants.extend([
                f"{city.lower().replace(' ', '')}-{state.lower()}",
                f"{city.lower().replace(' ', '-')}-{state.lower()}",
                f"{city.lower().replace(' ', '')}{state.lower()}",
            ])
        
        print(f"Testing variants: {location_variants}")
        
        for variant in location_variants:
            try:
                test_url = f"https://www.facebook.com/marketplace/{variant}/search/?query=motorcycle"
                print(f"🧪 Testing: {variant}")
                
                scraper._page.goto(test_url, wait_until="domcontentloaded", timeout=10000)
                final_url = scraper._page.url
                
                if variant in final_url and "category" not in final_url:
                    print(f"✅ Found working location ID: {variant}")
                    print(f"Final URL: {final_url}")
                    
                    # Save it
                    with open(".auth/location_id.txt", "w") as f:
                        f.write(variant)
                    print("💾 Saved to .auth/location_id.txt")
                    return variant
                else:
                    print(f"❌ {variant} -> {final_url}")
                    
            except Exception as e:
                print(f"❌ Error testing {variant}: {e}")
                continue
        
        print("❌ No working location ID found")
        return None
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return None
    finally:
        scraper.close()

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        location = sys.argv[1]
    else:
        location = input("Enter location (e.g., 'Portland, OR' or 'Vancouver, WA'): ")
    
    find_location_by_name(location)