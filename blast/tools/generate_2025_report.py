import sys
import os
import json
import requests
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

# Import Pest Models
from src.pest_models.insects import (
    cutworm_risk, armyworm_risk, ataenius_risk, 
    white_grub_risk, chinch_bug_risk, winter_moth_risk,
    tick_risk, mosquito_risk
)
from src.pest_models.diseases import dollar_spot_risk, brown_patch_risk, red_thread_risk, summer_patch_risk
from src.pest_models.ornamental_diseases import apple_scab_risk, dogwood_anthracnose_risk, cedar_apple_rust_risk, brown_rot_risk

def generate_report():
    print("Generating 2025 Pest Risk Report...")
    
    # Configuration
    YEAR = 2025
    LAT = 41.28
    LON = -72.49
    LOCATION_NAME = "Essex, CT (06426)"
    START_DATE = f"{YEAR}-01-01"
    END_DATE = f"{YEAR}-12-31"
    
    # 1. Fetch Weather Data (Full Year)
    print(f"Fetching weather data for {LOCATION_NAME} ({START_DATE} to {END_DATE})...")
    
    archive_url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": LAT,
        "longitude": LON,
        "start_date": START_DATE,
        "end_date": END_DATE,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,relative_humidity_2m_mean",
        "temperature_unit": "fahrenheit",
        "timezone": "auto"
    }
    
    try:
        response = requests.get(archive_url, params=params, timeout=10)
        response.raise_for_status()
        weather_data = response.json()
    except Exception as e:
        print(f"Error fetching weather data: {e}")
        return

    daily = weather_data.get('daily', {})
    dates = daily.get('time', [])
    tmax_list = daily.get('temperature_2m_max', [])
    tmin_list = daily.get('temperature_2m_min', [])
    
    if not dates:
        print("No weather data found.")
        return

    # 2. Load Registry for Pest Names
    registry_path = Path(__file__).parent.parent / 'data' / 'pest_registry.json'
    with open(registry_path, 'r') as f:
        registry = json.load(f)
        
    pests = registry.get('pests', [])
    pest_map = {p['id']: p for p in pests}
    
    # Risk Function Map
    risk_functions = {
        'cutworm': cutworm_risk,
        'armyworm': armyworm_risk,
        'ataenius': ataenius_risk,
        'white_grub': white_grub_risk,
        'chinch_bug': chinch_bug_risk,
        'winter_moth': winter_moth_risk,
        'dollar_spot': dollar_spot_risk,
        'brown_patch': brown_patch_risk,
        'red_thread': red_thread_risk,
        'summer_patch': summer_patch_risk,
        'apple_scab': apple_scab_risk,
        'dogwood_anthracnose': dogwood_anthracnose_risk,
        'cedar_apple_rust': cedar_apple_rust_risk,
        'brown_rot': brown_rot_risk, # Added brown_rot
        'tick': tick_risk,
        'mosquito': mosquito_risk
    }

    # Data Storage
    report_data = []

    print("Calculating daily risks...")
    
    # Iterate through every day
    for i, date_str in enumerate(dates):
        current_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        month = current_date.month
        
        # Get Daily Weather
        tmax = tmax_list[i]
        tmin = tmin_list[i]
        rh_mean = weather_data['daily']['relative_humidity_2m_mean'][i]
        precip = weather_data['daily']['precipitation_sum'][i]
        
        avg_temp = (tmax + tmin) / 2.0 if (tmax is not None and tmin is not None) else 0
        
        # Row Dictionary
        row = {
            "Date": date_str,
            "GDD (Base 50)": 0
        }
        
        # Calculate Base 50 GDD Accumulation (Jan 1 to Current Date)
        gdd50_accum = 0
        for j in range(i + 1):
            _tmax = tmax_list[j]
            _tmin = tmin_list[j]
            if _tmax is not None and _tmin is not None:
                _avg = (_tmax + _tmin) / 2.0
                gdd50_accum += max(0, _avg - 50)
        row["GDD (Base 50)"] = round(gdd50_accum, 0)

        # Calculate Risk for each Pest
        for pest in pests:
            pest_id = pest['id']
            pest_name = pest['name']
            
            risk_level = 1 # Default Low
            
            # --- INSECT LOGIC (GDD Based) ---
            if 'gdd_base' in pest.get('data_requirements', {}):
                base = pest['data_requirements']['gdd_base']
                
                # Calculate pest-specific GDD
                pest_gdd = 0
                if base == 50:
                    pest_gdd = gdd50_accum
                else:
                    for j in range(i + 1):
                        _tmax = tmax_list[j]
                        _tmin = tmin_list[j]
                        if _tmax is not None and _tmin is not None:
                            _avg = (_tmax + _tmin) / 2.0
                            pest_gdd += max(0, _avg - base)
                
                # Check Thresholds (Flexible Matching)
                thresholds = pest['thresholds']
                
                # Priority: Look for High first, then Moderate
                # We check ALL ranges. If multiple match, take the highest severity.
                
                for key, val in thresholds.items():
                    range_min = val['min']
                    range_max = val.get('max', 99999)
                    
                    if range_min <= pest_gdd <= range_max:
                        # Determine severity from key name
                        if 'high' in key.lower():
                            risk_level = 3
                        elif 'moderate' in key.lower() and risk_level < 3:
                            risk_level = 2
                        elif 'low' in key.lower() and risk_level < 2:
                            risk_level = 1

            # --- DISEASE LOGIC (Approximations) ---
            else:
                # Simple environmental triggers based on model types
                
                # Dollar Spot: Warm + Humid
                if pest_id == 'dollar_spot':
                    if (60 <= avg_temp <= 85) and (rh_mean >= 70 or precip >= 0.1):
                        risk_level = 3 if rh_mean >= 85 else 2
                
                # Brown Patch: Hot + Humid/Wet
                elif pest_id == 'brown_patch':
                    if (tmin >= 65 and tmax >= 85) and (rh_mean >= 75 or precip >= 0.1):
                         risk_level = 3
                    elif (tmin >= 60 and tmax >= 80) and (rh_mean >= 70):
                         risk_level = 2
                         
                # Summer Patch: Hot (Soil temp proxy)
                elif pest_id == 'summer_patch':
                    # Sustained heat > 83F
                    if avg_temp >= 83:
                         risk_level = 3
                    elif avg_temp >= 75:
                         risk_level = 2
                
                # Red Thread: Cool/Mild + Wet
                elif pest_id == 'red_thread':
                    if (55 <= avg_temp <= 75) and (rh_mean >= 80 or precip >= 0.1):
                         risk_level = 3 if precip >= 0.1 else 2
                
                # Apple Scab / Cedar Apple Rust: Wet Spring
                elif pest_id in ['apple_scab', 'cedar_apple_rust', 'dogwood_anthracnose']:
                    if month in [4, 5, 6]: # Spring window
                        if precip >= 0.1 or rh_mean >= 85:
                            risk_level = 3 if (50 <= avg_temp <= 75) else 2
                
                # Brown Rot: Warm + Wet (Late Spring/Summer)
                elif pest_id == 'brown_rot':
                    if month in [5, 6, 7, 8]:
                        if (65 <= avg_temp <= 80) and (precip >= 0.1 or rh_mean >= 80):
                            risk_level = 3
                
                # Ticks: >Freezing
                elif pest_id == 'tick':
                    if tmax >= 40:
                        risk_level = 2
                        if month in [5, 6, 7]: # Peak nymph season
                            risk_level = 3
                            
                # Mosquitoes: Warm
                elif pest_id == 'mosquito':
                    if tmin >= 50:
                        risk_level = 2
                        if tmax >= 80 and precip >= 0.05: # Breeding spikes
                            risk_level = 3

            # Text Representation for Excel
            if risk_level == 3:
                row[pest_name] = "HIGH"
            elif risk_level == 2:
                row[pest_name] = "MED"
            else:
                row[pest_name] = "LOW"
        
        report_data.append(row)

    # 3. Create DataFrame
    # Filter out columns we don't want as primary risk columns (keep pest names)
    # But for the requested format "row 1 dates, row 2 GDD, rest pest models" - 
    # The dataframe is currently: Date | GDD | Temp | Precip | RH | Pest1 | Pest2 ...
    # This maps to the user request but includes extra helper cols. I'll keep them for context or drop if strictly needed.
    # User asked: "row 1 dates, row 2 GDD, and the rest ... one per row"
    # Actually, the user asked for a Transposed format?
    # "row 1 containing dates, row 2 containing GDD, and the rest of the rows containing a pest model"
    # YES, they want dates across the top (Columns).
    
    df_raw = pd.DataFrame(report_data)
    
    # Transpose Logic
    # 1. Set Date as Index
    df_raw.set_index('Date', inplace=True)
    
    # 2. Transpose (Dates become columns)
    df_transposed = df_raw.T
    
    # 4. Write to Excel
    output_file = "2025_Pest_Risk_Report.xlsx"
    print(f"Writing to {output_file}...")
    
    writer = pd.ExcelWriter(output_file, engine='openpyxl')
    df_transposed.to_excel(writer, index=True, header=True, sheet_name='2025 Risks')
    
    workbook = writer.book
    worksheet = writer.sheets['2025 Risks']
    
    # Get all cells and apply styling
    from openpyxl.styles import PatternFill, Font, Alignment
    
    red_style = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')
    red_font = Font(color='9C0006')
    
    yellow_style = PatternFill(start_color='FFEB9C', end_color='FFEB9C', fill_type='solid')
    yellow_font = Font(color='9C5700')
    
    green_style = PatternFill(start_color='C6EFCE', end_color='C6EFCE', fill_type='solid')
    green_font = Font(color='006100')
    
    # Freeze Name column AND GDD Row (Rows 1 & 2)
    # B3: Freezes Rows 1-2 and Column A
    worksheet.freeze_panes = 'B3'
    
    for row in worksheet.iter_rows():
        for cell in row:
            val = cell.value
            cell.alignment = Alignment(horizontal='center')
            
            if val == "HIGH":
                cell.fill = red_style
                cell.font = red_font
            elif val == "MED":
                cell.fill = yellow_style
                cell.font = yellow_font
            elif val == "LOW":
                cell.fill = green_style
                cell.font = green_font
                
    writer.close()
    print("Report generated successfully.")

if __name__ == "__main__":
    generate_report()
