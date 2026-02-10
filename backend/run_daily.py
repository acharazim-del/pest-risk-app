import requests

BACKEND_URL = "http://localhost:8000/api/run-daily"


def run_daily():
    try:
        response = requests.post(BACKEND_URL, timeout=30)
        print("Daily update:", response.json())
    except Exception as exc:
        print("Error calling run-daily:", exc)


if __name__ == "__main__":
    run_daily()
