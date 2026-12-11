import json
import os

list_path = 'data/species_list.txt'
json_path = 'data/drought_tolerance.json'

if not os.path.exists(list_path):
    print(f"Error: {list_path} not found.")
    exit(1)

with open(list_path, 'r', encoding='utf-8') as f:
    lines = [l.strip() for l in f.readlines() if l.strip()]

db = []
for line in lines:
    # Format: Common Name (Scientific Name)
    # E.g.: "African Violet (Saintpaulia)"
    parts = line.split('(')
    if len(parts) >= 2:
        common = parts[0].strip()
        scientific = parts[-1].strip(')')
    else:
        common = line
        scientific = line

    db.append({
        "species": scientific,
        "common_name": common,
        "drought_tolerance": "Moderate", # Default
        "tolerance_score": 3
    })

with open(json_path, 'w', encoding='utf-8') as f:
    json.dump(db, f, indent=2)

print(f"Successfully wrote {len(db)} entries to {json_path}")
