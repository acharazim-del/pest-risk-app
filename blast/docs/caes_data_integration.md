# Connecticut Weather Data Integration Guide

## Data Source
**Connecticut Agricultural Experiment Station (CAES)**  
URL: https://portal.ct.gov/CAES/Weather-Data/Weather/Remote-Weather-Data

## Available Locations
The CAES provides historical weather data and GDD calculations for multiple Connecticut stations:
- **Griswold, CT** (Eastern CT)
- **Hamden, CT** (New Haven County) - *Near zip 06517*
- **Windsor, CT** (Hartford County)
- **Wallingford, CT** (Gouveia Station)
- **Newport, RI** (Regional comparison)
- **Deerfield, MA** (Regional comparison)

## Data Format
Data is provided as **PDF files** containing:
- Daily weather summaries
- Growing Degree Day (GDD) calculations with multiple base temperatures
- Temperature (High/Low)
- Precipitation
- Date ranges vary by year and station

## Historical Coverage
- **2012-2016**: Regular updates throughout growing season
- Data includes cumulative GDD charts
- Most complete data for Hamden, Windsor, and Griswold

## Integration Strategy

### Option 1: Manual Data Entry (Short-term)
For proof of concept, manually extract key GDD values from PDFs:

1. Download relevant PDF for your location (e.g., Hamden 2015)
2. Extract cumulative GDD values for specific dates
3. Add to `data/gdd_historical.json`:

```json
{
  "stations": {
    "hamden_ct": {
      "name": "Hamden, CT",
      "zip_codes": ["06517", "06514"],
      "lat": 41.38,
      "lon": -72.90,
      "historical_gdd": {
        "2015": {
          "2015-05-01": {"base_50": 150.5, "base_55": 85.2},
          "2015-06-01": {"base_50": 450.3, "base_55": 280.1},
          "2015-07-01": {"base_50": 850.7, "base_55": 620.5}
        },
        "2022": {
          "2022-08-15": {"base_50": 1850.0, "base_55": 1520.0}
        }
      }
    }
  }
}
```

### Option 2: PDF Parsing (Medium-term)
Use Python PDF libraries to extract tabular data:

```python
# tools/import_caes_data.py
import PyPDF2  # or pdfplumber, tabula-py
import json

def parse_caes_pdf(pdf_path, station_name):
    # Extract GDD table from PDF
    # Parse dates and GDD values
    # Return structured data
    pass
```

### Option 3: API/Web Scraping (Long-term)
Check if CAES offers:
- Direct data downloads (CSV/Excel)
- API access
- Contact: weather@ct.gov for bulk data requests

## Mapping Zip Codes to Stations

For the pest dashboard location input, map zip codes to nearest CAES station:

```python
# Add to src/weather_service.py or new src/station_mapper.py
CT_STATIONS = {
    '06517': 'hamden_ct',      # Hamden
    '06514': 'hamden_ct',      # Hamden
    '06106': 'windsor_ct',     # Hartford area -> Windsor
    '06376': 'griswold_ct',    # Eastern CT -> Griswold
    # ... more mappings
}

def get_station_for_location(zip_code):
    return CT_STATIONS.get(zip_code, 'hamden_ct')  # Default to Hamden
```

## Usage in Pest Dashboard

Once historical GDD data is imported:

1. **Location Input**: User enters zip code (e.g., "06517")
2. **Station Mapping**: System maps to "hamden_ct" station
3. **Date Selection**: User selects historical date (e.g., "2015-07-15")
4. **GDD Lookup**: System retrieves GDD value for that station/date
5. **Risk Calculation**: Pest models evaluate risk based on actual historical GDD

## Quick Start for Testing

For immediate testing with Hamden (zip 06517):

1. Download: [Hamden 2015 Data](https://portal.ct.gov/-/media/caes/documents/weather_data/2015/hamdenweatherdata2015pdf.pdf)
2. Manually extract a few key dates' GDD values
3. Add to `data/gdd_historical.json`
4. Update `get_cumulative_gdd()` to check this file first before database

## Next Steps

1. [ ] Create `data/gdd_historical.json` with sample data
2. [ ] Modify `src/gdd.py` to support historical lookup
3. [ ] Add station mapping logic
4. [ ] Test with known dates (e.g., compare 2022-08-15 drought)
5. [ ] Expand to automated PDF parsing for bulk import
