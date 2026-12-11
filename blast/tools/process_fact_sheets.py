import json
import re

INPUT_FILE = "data/fact_sheet_index.json"
OUTPUT_FILE = "data/pest_library.json"

def process_fact_sheets():
    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        sheets = json.load(f)
    
    library = []
    
    for sheet in sheets:
        title = sheet['title']
        url = sheet['url']
        
        # Heuristics to categorize
        category = "General"
        pest_name = title
        scientific_name = None
        host_plant = None
        
        # Clean title
        title = title.replace('\u00a0', ' ').strip()
        
        # Extract Scientific Name in parens
        match = re.search(r'\((.*?)\)', title)
        if match:
            scientific_name = match.group(1)
            # Remove scientific name from common name if it's at the end
            # e.g. "European Earwig (Forficula auricularia)" -> "European Earwig"
            # But be careful of "Diseases of (Plant)"
            common_part = title[:match.start()].strip()
            # If the parens were at the end, use the first part as pest name
            if title.endswith(')'):
                pest_name = common_part
        
        # Categorize based on keywords
        lower_title = title.lower()
        if "disease" in lower_title or "blight" in lower_title or "rust" in lower_title or "rot" in lower_title or "wilt" in lower_title or "scab" in lower_title or "canker" in lower_title or "mildew" in lower_title or "spot" in lower_title:
            category = "Disease"
        elif "insect" in lower_title or "beetle" in lower_title or "moth" in lower_title or "borer" in lower_title or "fly" in lower_title or "scale" in lower_title or "aphid" in lower_title or "mite" in lower_title or "weevil" in lower_title or "bug" in lower_title or "worm" in lower_title or "caterpillar" in lower_title:
            category = "Insect"
        elif "growing" in lower_title or "planting" in lower_title or "pruning" in lower_title or "fertiliz" in lower_title or "care of" in lower_title:
            category = "Cultural/Management"
        elif "weed" in lower_title:
            category = "Weed"
            
        # Try to guess host plant (very simple heuristic)
        # "X of Y" -> Y might be host
        if " of " in lower_title:
            parts = title.split(" of ")
            if len(parts) > 1:
                potential_host = parts[1]
                # Clean up host string
                potential_host = re.split(r'[,(]', potential_host)[0].strip()
                host_plant = potential_host

        entry = {
            "title": title,
            "url": url,
            "category": category,
            "estimated_pest_name": pest_name,
            "estimated_scientific_name": scientific_name,
            "estimated_host": host_plant
        }
        library.append(entry)

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(library, f, indent=2)
    
    print(f"Processed {len(library)} entries into {OUTPUT_FILE}")

if __name__ == "__main__":
    process_fact_sheets()
