import requests
from bs4 import BeautifulSoup
import json
import os

URL = "https://portal.ct.gov/caes/publications/publications/listing-of-all-available-insect-pest-plant-and-miscellaneous-fact-sheets"
OUTPUT_FILE = "data/fact_sheet_index.json"

def scrape_fact_sheets():
    print(f"Fetching {URL}...")
    try:
        response = requests.get(URL)
        response.raise_for_status()
    except Exception as e:
        print(f"Failed to fetch URL: {e}")
        return

    soup = BeautifulSoup(response.content, 'html.parser')
    
    fact_sheets = []
    
    # The page structure is a bit loose, but links are generally in lists.
    # We'll look for all <a> tags within the main content area if possible, 
    # or just all links that look like fact sheets.
    # Given the markdown I saw earlier, they are in sections "I. Insects..." etc.
    
    # Strategy: Find all links, filter by those that have href and title text.
    # We can filter out navigation links by checking if they are relevant file types (pdf) or absolute paths to 'fact-sheets'
    
    for a in soup.find_all('a', href=True):
        href = a['href']
        text = a.get_text(strip=True)
        
        if not text:
            continue
            
        # Filter logic:
        # 1. Must be a link to a PDF or a CAES fact sheet page
        # 2. Should probably skip simple navigation links like "Home", "Contact Us"
        
        is_relevant = False
        if href.lower().endswith('.pdf'):
            is_relevant = True
        elif '/caes/fact-sheets/' in href:
            is_relevant = True
        elif '/publications/fact_sheets/' in href:
             is_relevant = True
             
        if is_relevant:
            # Clean up the URL
            if href.startswith('/'):
                href = 'https://portal.ct.gov' + href
            
            fact_sheets.append({
                "title": text,
                "url": href
            })

    # Remove duplicates
    seen = set()
    unique_sheets = []
    for sheet in fact_sheets:
        key = (sheet['title'], sheet['url'])
        if key not in seen:
            seen.add(key)
            unique_sheets.append(sheet)

    print(f"Found {len(unique_sheets)} fact sheets.")
    
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(unique_sheets, f, indent=2)
    
    print(f"Saved to {OUTPUT_FILE}")

if __name__ == "__main__":
    scrape_fact_sheets()
