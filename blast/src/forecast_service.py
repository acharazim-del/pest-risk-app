from datetime import datetime, timedelta

import requests

from .gdd import calc_degree_day_sine
from .pest_models.diseases import smith_kerns_probability

class ForecastService:
    def __init__(self):
        self.base_url_forecast = "https://api.open-meteo.com/v1/forecast"
        self.base_url_archive = "https://archive-api.open-meteo.com/v1/archive"

    def fetch_forecast(self, lat, lon):
        """Fetches 14-day forecast + calculated risks."""
        
        # 1. Fetch Baseline GDD (Jan 1 - Yesterday)
        baseline_gdd = self._fetch_gdd_baseline(lat, lon)
        
        # 2. Fetch Forecast Data
        params = {
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,relative_humidity_2m_mean",
            "temperature_unit": "fahrenheit",
            "precipitation_unit": "inch",
            "timezone": "auto",
            "forecast_days": 14
        }
        
        try:
            response = requests.get(self.base_url_forecast, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            daily = data.get('daily', {})
            return self._process_forecast_data(daily, baseline_gdd)
            
        except Exception as e:
            print(f"Error serving forecast: {e}")
            return []

    def _fetch_gdd_baseline(self, lat, lon):
        """Fetches GDD accumulation from Jan 1st to Yesterday."""
        now = datetime.now()
        start_date = datetime(now.year, 1, 1).date()
        end_date = (now - timedelta(days=1)).date()
        
        if start_date > end_date:
            return 0 

        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date.strftime("%Y-%m-%d"),
            "end_date": end_date.strftime("%Y-%m-%d"),
            "daily": "temperature_2m_max,temperature_2m_min",
            "temperature_unit": "fahrenheit",
            "timezone": "auto"
        }

        try:
            response = requests.get(self.base_url_archive, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            daily = data.get('daily', {})
            tmaxs = daily.get('temperature_2m_max', [])
            tmins = daily.get('temperature_2m_min', [])
            
            total_gdd = 0
            for tmax, tmin in zip(tmaxs, tmins):
                if tmax is not None and tmin is not None:
                    total_gdd += self._calculate_gdd(tmax, tmin)
            
            return total_gdd

        except Exception as e:
            print(f"Error fetching baseline GDD: {e}")
            return 0

    def _process_forecast_data(self, daily, current_total_gdd):
        dates = daily.get('time', [])
        tmaxs = daily.get('temperature_2m_max', [])
        tmins = daily.get('temperature_2m_min', [])
        precips = daily.get('precipitation_sum', [])
        rhs = daily.get('relative_humidity_2m_mean', [])

        forecast_data = []
        
        for i, date_str in enumerate(dates):
            tmax = tmaxs[i]
            tmin = tmins[i]
            precip = precips[i]
            rh = rhs[i]
            avg_temp = (tmax + tmin) / 2.0

            # 1. GDD Forecast
            gdd = self._calculate_gdd(tmax, tmin)
            current_total_gdd += gdd
            gdd_error = self._get_error_margin(i)
            
            # 2. Disease Risks
            ds_risk = self._check_dollar_spot(avg_temp, rh, precip)
            rt_risk = self._check_red_thread(avg_temp, rh, precip)
            
            # 3. Apply Weighting
            weight = self._get_confidence_weight(i)
            ds_score = ds_risk * weight
            rt_score = rt_risk * weight
            
            forecast_data.append({
                "day_index": i,
                "date": date_str,
                "gdd": round(gdd, 1),
                "total_gdd": round(current_total_gdd, 1),
                "gdd_error": gdd_error,
                "dollar_spot_risk": self._get_risk_label(ds_score),
                "red_thread_risk": self._get_risk_label(rt_score),
                "confidence": int(weight * 100)
            })
            
        return forecast_data

    def _calculate_gdd(self, tmax, tmin, base=50):
        return calc_degree_day_sine(tmax, tmin, base)

    def _get_error_margin(self, day_index):
        if day_index <= 2: return 1
        elif day_index <= 7: return 3
        else: return 5

    def _get_confidence_weight(self, day_index):
        if day_index <= 2: return 1.0
        elif day_index <= 7: return 0.8
        else: return 0.5

    def _check_dollar_spot(self, avg_temp, rh, precip):
        if avg_temp is None or rh is None or avg_temp < 50.0 or avg_temp > 95.0:
            return 1
        prob = smith_kerns_probability(avg_temp, rh)
        if prob >= 20.0:
            return 3
        if prob >= 10.0:
            return 2
        return 1

    def _check_red_thread(self, avg_temp, rh, precip):
        if avg_temp is None or rh is None or avg_temp < 42.0 or avg_temp > 80.0:
            return 1
        if 60.0 <= avg_temp <= 75.0 and (rh >= 80.0 or (precip or 0) >= 0.15):
            return 3
        if 45.0 <= avg_temp <= 78.0 and (rh >= 75.0 or (precip or 0) >= 0.1):
            return 2
        return 1

    def _get_risk_label(self, score):
        if score >= 2.5: return "High"
        elif score >= 1.5: return "Moderate"
        else: return "Low"
