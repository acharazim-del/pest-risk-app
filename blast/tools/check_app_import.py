import sys
import os

# Add src to path
sys.path.append(os.getcwd())

try:
    print("Attempting to import src.app...")
    import src.app
    print("SUCCESS: src.app imported successfully.")
except Exception as e:
    print(f"FAILURE: {e}")
    import traceback
    traceback.print_exc()
