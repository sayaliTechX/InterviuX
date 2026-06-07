import os
from google import genai
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("GEMINI_API_KEY not found")
else:
    client = genai.Client(api_key=api_key)
    print("Listing models...")
    try:
        # The new SDK has a different way to list models
        for m in client.models.list():
            print(f"Name: {m.name}, Capabilities: {m.supported_actions}")
    except Exception as e:
        print(f"Error: {e}")
