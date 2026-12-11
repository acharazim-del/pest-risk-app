import requests
import pandas as pd
from datetime import datetime, timedelta
import sys
import os

# Configuration
LAT = 41.28
LON = -72.49
LOCATION_NAME = "Essex, CT (06426)"

def fetch_forecast():
    print(f"Fetching 14-day forecast for {LOCATION_NAME}...")
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": LAT,
        "longitude": LON,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,relative_humidity_2m_mean",
        "temperature_unit": "fahrenheit",
        "precipitation_unit": "inch",
        "timezone": "auto",
        "forecast_days": 14
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"Error fetching forecast: {e}")
        return None

def fetch_gdd_baseline():
    """Fetches GDD accumulation from Jan 1st to Yesterday."""
    now = datetime.now()
    start_date = datetime(now.year, 1, 1).date()
    end_date = (now - timedelta(days=1)).date()
    
    if start_date > end_date:
        return 0 # Should only happen on Jan 1st

    print(f"Fetching YTD Baseline (Jan 1 - {end_date})...")
    
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": LAT,
        "longitude": LON,
        "start_date": start_date.strftime("%Y-%m-%d"),
        "end_date": end_date.strftime("%Y-%m-%d"),
        "daily": "temperature_2m_max,temperature_2m_min",
        "temperature_unit": "fahrenheit",
        "timezone": "auto"
    }

    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        daily = data.get('daily', {})
        tmaxs = daily.get('temperature_2m_max', [])
        tmins = daily.get('temperature_2m_min', [])
        
        total_gdd = 0
        for tmax, tmin in zip(tmaxs, tmins):
            if tmax is not None and tmin is not None:
                gdd = calculate_gdd(tmax, tmin)
                total_gdd += gdd
        
        print(f"Baseline GDD: {total_gdd:.1f}")
        return total_gdd

    except Exception as e:
        print(f"Error fetching baseline GDD: {e}")
        return 0

def calculate_gdd(tmax, tmin, base=50):
    if tmax is None or tmin is None:
        return 0
    avg = (tmax + tmin) / 2.0
    return max(0, avg - base)

def get_error_margin(day_index):
    # Heuristic error margin for GDD
    if day_index <= 2:
        return 1 # High confidence
    elif day_index <= 7:
        return 3 # Medium confidence
    else:
        return 5 # Low confidence

def get_confidence_weight(day_index):
    # Weighting for Disease Risk
    if day_index <= 2:
        return 1.0 # High
    elif day_index <= 7:
        return 0.8 # Medium
    else:
        return 0.5 # Low

def check_dollar_spot(avg_temp, rh, precip):
    # Approx: Warm + Humid
    if (60 <= avg_temp <= 85) and (rh >= 70 or precip >= 0.1):
        return 3 if rh >= 85 else 2
    return 1

def check_red_thread(avg_temp, rh, precip):
    # Approx: Cool/Mild + Wet
    if (55 <= avg_temp <= 75) and (rh >= 80 or precip >= 0.1):
        return 3 if precip >= 0.1 else 2
    return 1

def get_risk_label(score):
    if score >= 2.5:
        return "HIGH"
    elif score >= 1.5:
        return "MODERATE"
    else:
        return "LOW"

def main():
    # 1. Get Baseline
    current_total_gdd = fetch_gdd_baseline()

    # 2. Get Forecast
    data = fetch_forecast()
    if not data:
        return

    daily = data.get('daily', {})
    dates = daily.get('time', [])
    tmaxs = daily.get('temperature_2m_max', [])
    tmins = daily.get('temperature_2m_min', [])
    precips = daily.get('precipitation_sum', [])
    rhs = daily.get('relative_humidity_2m_mean', [])

    forecast_data = []

    print("\nProcessing Forecast...")
    
    for i, date_str in enumerate(dates):
        tmax = tmaxs[i]
        tmin = tmins[i]
        precip = precips[i]
        rh = rhs[i]
        avg_temp = (tmax + tmin) / 2.0

        # 1. GDD Forecast
        gdd = calculate_gdd(tmax, tmin, base=50)
        current_total_gdd += gdd  # Update running total
        gdd_error = get_error_margin(i)
        
        # 2. Disease Risks (Raw 1-3)
        ds_risk_raw = check_dollar_spot(avg_temp, rh, precip)
        rt_risk_raw = check_red_thread(avg_temp, rh, precip)
        
        # 3. Apply Weighting
        weight = get_confidence_weight(i)
        ds_score = ds_risk_raw * weight
        rt_score = rt_risk_raw * weight
        
        # 4. Get Labels
        ds_label = get_risk_label(ds_score)
        rt_label = get_risk_label(rt_score)

        forecast_data.append({
            "Day": i,
            "Date": date_str,
            "High (F)": tmax,
            "Low (F)": tmin,
            "Precip (in)": precip,
            "RH (%)": rh,
            "GDD": round(gdd, 1),
            "Total GDD": round(current_total_gdd, 1),
            "GDD Error": f"+/- {gdd_error}",
            "Dollar Spot Risk": ds_label,
            "Red Thread Risk": rt_label,
            "Confidence": f"{int(weight*100)}%"
        })

    # Output details
    df = pd.DataFrame(forecast_data)
    
    # Save to Excel
    output_file = "14_Day_Forecast.xlsx"
    print(f"\nWriting report to {output_file}...")
    
    with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Forecast')
        
        # Formatting
        workbook = writer.book
        worksheet = writer.sheets['Forecast']
        from openpyxl.styles import PatternFill, Font, Alignment
        
        red_style = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')
        red_font = Font(color='9C0006')
        
        yellow_style = PatternFill(start_color='FFEB9C', end_color='FFEB9C', fill_type='solid')
        yellow_font = Font(color='9C5700')
        
        green_style = PatternFill(start_color='C6EFCE', end_color='C6EFCE', fill_type='solid')
        green_font = Font(color='006100')
        
        header_fill = PatternFill(start_color='DDDDDD', end_color='DDDDDD', fill_type='solid')
        
        # Header
        for cell in worksheet[1]:
            cell.fill = header_fill
            cell.font = Font(bold=True)
            
        # Highlight Total GDD Column (Yellow)
        total_gdd_col_idx = None
        for cell in worksheet[1]:
            if cell.value == "Total GDD":
                total_gdd_col_idx = cell.column
                break
        
        gdd_fill = PatternFill(start_color='FFFF99', end_color='FFFF99', fill_type='solid') # Light bright yellow
        
        if total_gdd_col_idx:
            for row in worksheet.iter_rows(min_row=2):
                cell = row[total_gdd_col_idx - 1]
                cell.fill = gdd_fill
                cell.alignment = Alignment(horizontal='center')

        # Data Rows (Risk Coloring)
        for row in worksheet.iter_rows(min_row=2):
            for cell in row:
                if cell.column == total_gdd_col_idx: # Skip re-coloring Total GDD
                    continue
                    
                cell.alignment = Alignment(horizontal='center')
                val = cell.value
                
                if val == "HIGH":
                    cell.fill = red_style
                    cell.font = red_font
                elif val == "MODERATE":
                    cell.fill = yellow_style
                    cell.font = yellow_font
                elif val == "LOW":
                    cell.fill = green_style
                    cell.font = green_font

    # Print Console Summary
    print("\n--- 14-Day Forecast Summary ---")
    print(df[['Date', 'GDD', 'Total GDD', 'GDD Error', 'Dollar Spot Risk', 'Red Thread Risk', 'Confidence']].to_string(index=False))
    print(f"\nReport saved to: {os.path.abspath(output_file)}")

if __name__ == "__main__":
    main()
