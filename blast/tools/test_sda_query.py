import requests
import json

def test_sda_query():
    # Example mukey from previous test (Hamden, CT)
    mukey = "3395725"
    
    # Soil Data Access (SDA) REST Endpoint
    url = "https://SDMDataAccess.sc.egov.usda.gov/Tabular/post.rest"
    
    # T-SQL Query to inspect component and chorizon tables
    # "cokey" is the component key, "chkey" is horizon key.
    # We want to see if we can get 'sandtotal_r', 'awc_r' (available water capacity), 'restrictivedepth'
    # Fetch all horizons for the major component to calculate averages in Python
    query = f"""
        SELECT 
            c.cokey, c.compname, c.comppct_r, 
            ch.hzdept_r, ch.hzdepb_r, ch.sandtotal_r, ch.claytotal_r, ch.awc_r
        FROM mapunit AS m
        INNER JOIN component AS c ON c.mukey = m.mukey
        INNER JOIN chorizon AS ch ON ch.cokey = c.cokey
        WHERE m.mukey = '{mukey}'
        AND c.majcompflag = 'Yes'
        ORDER BY c.cokey, ch.hzdept_r
    """
    
    payload = {
        "query": query,
        "format": "JSON+COLUMNNAME"
    }
    
    print(f"Querying SDA for mukey {mukey}...")
    try:
        response = requests.post(url, json=payload, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            print("SUCCESS: Data received.")
            print(json.dumps(data, indent=2))
            
            # Check if we got rows
            if "Table" in data and len(data["Table"]) > 0:
                print(f"Map Unit Name: {data['Table'][0]['muname']}")
        else:
            print(f"Failed: {response.status_code}")
            print(response.text)
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_sda_query()
