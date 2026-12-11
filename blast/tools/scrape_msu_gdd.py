import requests
from bs4 import BeautifulSoup
import json
import os
import re

URL = "https://www.canr.msu.edu/ipm/agriculture/christmas_trees/gdd_of_landscape_insects"
OUTPUT_FILE = "data/insect_gdd.json"

def scrape_gdd():
    print(f"Fetching {URL}...")
    try:
        response = requests.get(URL)
        response.raise_for_status()
    except Exception as e:
        print(f"Failed to fetch URL: {e}")
        return

    soup = BeautifulSoup(response.content, 'html.parser')
    
    # The data is likely in a <table>
    # Let's try to find the main table
    tables = soup.find_all('table')
    
    if not tables:
        print("No tables found!")
        return
        
    print(f"Found {len(tables)} tables. Parsing the largest one...")
    
    # Assume the largest table is the one we want
    main_table = max(tables, key=lambda t: len(t.find_all('tr')))
    
    entries = []
    
    # Skip header row if exists
    rows = main_table.find_all('tr')
    
    # Try to detect headers to be safe, but we'll assume standard layout based on observation
    # Headers are likely: Management Phase, Insect, Life Stage, GDD
    
    for row in rows:
        cols = row.find_all(['td', 'th'])
        # We expect around 4-5 columns
        # Based on text dump: Priority, Pest, Event, GDD range, Map Links
        
        # Clean text
        texts = [c.get_text(strip=True) for c in cols]
        
        # Heuristic to skip header or empty rows
        if not texts or len(texts) < 3:
            continue
            
        # Check if it's a header row
        if "Insect" in texts or "GDD" in texts:
            continue
            
        # Structure varies, but usually:
        # Col 0: Priority/Phase (e.g. 1, 2, 3)
        # Col 1: Insect Name
        # Col 2: Life Stage / Event
        # Col 3: GDD Range
        # Col 4: Links (optional or combined)
        
        if len(texts) >= 4:
            entry = {
                "management_phase": texts[0],
                "insect": texts[1],
                "event": texts[2],
                "gdd_threshold": texts[3]
            }
            
            # Simple GDD parsing to get numeric start value for sorting/logic
            gdd_str = texts[3]
            match = re.search(r'(\d+)', gdd_str)
            if match:
                entry['gdd_start'] = int(match.group(1))
            else:
                entry['gdd_start'] = 99999 # Place at end/unknown
                
            entries.append(entry)
            
    print(f"Extracted {len(entries)} entries.")
    
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(entries, f, indent=2)
        
    print(f"Saved to {OUTPUT_FILE}")

if __name__ == "__main__":
    scrape_gdd()
