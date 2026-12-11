import requests
import re

def test_soil_parser():
    lat = 41.41
    lon = -72.90
    
    # This endpoint is known to work (returns HTML fragment)
    url = f"https://casoilresource.lawr.ucdavis.edu/soil_web/reflector_api/soils.php?what=mapunit&lat={lat}&lon={lon}"
    
    print(f"Querying {url}...")
    try:
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            content = response.text
            print(f"Content length: {len(content)}")
            
            # Regex to find mukey
            # Look for mukey=12345
            match = re.search(r"mukey=(\d+)", content)
            if match:
                mukey = match.group(1)
                print(f"SUCCESS: Found mukey: {mukey}")
                
                 # Now can we get the Map Unit Name?
                # detailed link: https://casoilresource.lawr.ucdavis.edu/soil_web/ssurgo.php?action=explain_mapunit&mukey={mukey}
                # Let's try to fetch that and see if it has the name in title or h1
                detail_url = f"https://casoilresource.lawr.ucdavis.edu/soil_web/ssurgo.php?action=explain_mapunit&mukey={mukey}"
                print(f"Fetching details from {detail_url}...")
                resp2 = requests.get(detail_url)
                if resp2.status_code == 200:
                    # Naive scrape for Title or Map Unit Name
                    # Usually present in <title> or first <b>/<h1>
                    title_match = re.search(r"<title>(.*?)</title>", resp2.text, re.IGNORECASE)
                    if title_match:
                         print(f"Page Title: {title_match.group(1)}")
            else:
                print("FAIL: No mukey found in content.")
                print(content[:200])
        else:
            print(f"Failed: {response.status_code}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_soil_parser()
