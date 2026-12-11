import requests
from bs4 import BeautifulSoup

URL = "https://portal.ct.gov/caes/weather-data/weather/weather-data"

def debug_scrape():
    print(f"Fetching {URL}...")
    try:
        response = requests.get(URL)
        response.raise_for_status()
    except Exception as e:
        print(f"Failed to fetch URL: {e}")
        return

    soup = BeautifulSoup(response.content, 'html.parser')
    text = soup.get_text()
    
    print("--- FIRST 50 LINES ---")
    lines = text.split('\n')
    for i, line in enumerate(lines[:50]):
        print(f"{i}: {repr(line)}")
        
    print("\n--- FINDING 'Monthly Total' ---")
    for i, line in enumerate(lines):
        if "Monthly Total" in line:
            print(f"Found 'Monthly Total' at line {i}: {repr(line)}")
            # Print context
            print(f"  Next 5 lines:")
            for j in range(1, 6):
                if i+j < len(lines):
                    print(f"    {i+j}: {repr(lines[i+j])}")
            break

if __name__ == "__main__":
    debug_scrape()
