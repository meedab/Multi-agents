
import sys
import os

# Add the parent directory to sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "agents_platform")))

# Apply the pyparsing patch if needed
def patch_pyparsing():
    try:
        import pyparsing
        if hasattr(pyparsing, '_ParserElement'):
            pyparsing._ParserElement._regex_cache_size = 0
            print("DEBUG: Pyparsing patch applied.")
    except Exception as e:
        print(f"DEBUG: Pyparsing patch skipped: {e}")

patch_pyparsing()

print("🚀 Starting Agents Platform Server...", flush=True)

from agents_platform.app import app
import uvicorn

if __name__ == "__main__":
    print("✅ Application loaded, running uvicorn...", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
