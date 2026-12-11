import requests
from bs4 import BeautifulSoup
import json
import os
import re

URL = "https://portal.ct.gov/caes/weather-data/weather/weather-data"
OUTPUT_FILE = "data/rainfall_history.json"

def scrape_rainfall():
    print(f"Fetching {URL}...")
    try:
        response = requests.get(URL)
        response.raise_for_status()
    except Exception as e:
        print(f"Failed to fetch URL: {e}")
        return

    soup = BeautifulSoup(response.content, 'html.parser')
    text = soup.get_text()
    
    # Text is very sparse with many newlines.
    # We need to tokenize it to find patterns.
    tokens = text.split()
    
    data = {"yearly_history": {}}
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    
    # State machine approach
    # Trigger: "Monthly" followed immediately by "Total"
    # Action: The NEXT 12 tokens that are numbers are the data for the current year.
    # Trigger: A 4-digit Year (19xx or 20xx)
    # Action: Set current_year
    
    current_year = None
    i = 0
    while i < len(tokens):
        token = tokens[i]
        
        # Check for Year
        if re.match(r'^(19|20)\d{2}$', token):
            try:
                y = int(token)
                # Heuristic: Valid year range for this data
                if 1930 < y < 2100:
                    current_year = y
            except:
                pass
        
        # Check for "Monthly Total"
        if token == "Monthly" and i+1 < len(tokens) and tokens[i+1] == "Total":
            if current_year:
                # Look ahead for 12 floats
                values = []
                j = i + 2
                while len(values) < 12 and j < len(tokens):
                    val_str = tokens[j]
                    try:
                        # Handle potential junk if not a number
                        v = float(val_str)
                        values.append(v)
                    except ValueError:
                        # If we hit a non-number and we haven't found 12 yet, 
                        # it might be missing data or a weird limit.
                        # But looking at debug output, usually numbers follow directly.
                        # Unless "Cumulative" comes up early?
                        pass
                    j += 1
                
                # If we got 12 distinct values, save them
                if len(values) == 12:
                    data["yearly_history"][current_year] = dict(zip(months, values))
                    print(f"Captured {current_year}: {values}")
                    # Clear year so we don't reuse it for the next block unless we see a new year
                    current_year = None
            i += 1 # Skip "Total"
            
        i += 1

    # Calculate Normals
    if data["yearly_history"]:
        sums = {m: 0.0 for m in months}
        counts = {m: 0 for m in months}
        
        for year, monthly_data in data["yearly_history"].items():
            for m, val in monthly_data.items():
                sums[m] += val
                counts[m] += 1
        
        calced_normals = {}
        for m in months:
            if counts[m] > 0:
                calced_normals[m] = round(sums[m] / counts[m], 2)
        
        data["calculated_normals_from_history"] = calced_normals
        print(f"Calculated normals from {len(data['yearly_history'])} years of data.")

    print(f"Extracted {len(data['yearly_history'])} years of rainfall data.")
    
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
        
    print(f"Saved to {OUTPUT_FILE}")

if __name__ == "__main__":
    scrape_rainfall()
