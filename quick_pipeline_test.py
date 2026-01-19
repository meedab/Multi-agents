"""
Quick test to check if the pipeline actually returns the new structure
"""
import requests
import json

# Create test file
with open("quick_test.txt", "w", encoding="utf-8") as f:
    f.write("Test document with some content for validation.")

# Test pipeline
with open("quick_test.txt", "rb") as f:
    files = {"file": ("test.txt", f, "text/plain")}
    data = {
        "max_chunks": 50,
        "return_embeddings": False
    }
    
    response = requests.post(
        "http://localhost:8000/agents/universal/pipeline",
        files=files,
        data=data,
        timeout=60
    )

print("Status Code:", response.status_code)
print("\nResponse Keys:")
result = response.json()
print(json.dumps(list(result.keys()), indent=2))

if "insights" in result:
    print("\n✅ 'insights' key found!")
    print("Insights keys:", list(result["insights"].keys()))
else:
    print("\n❌ 'insights' key NOT found")

if "pro_metrics" in result:
    print("\n✅ 'pro_metrics' key found!")
    print("Pro metrics keys:", list(result["pro_metrics"].keys()))
    if "performance" in result["pro_metrics"]:
        print("Performance keys:", list(result["pro_metrics"]["performance"].keys()))
else:
    print("\n❌ 'pro_metrics' key NOT found")

# Cleanup
import os
os.remove("quick_test.txt")
