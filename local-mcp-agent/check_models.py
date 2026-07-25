import json
import urllib.request

try:
    with urllib.request.urlopen("http://localhost:11434/v1/models") as response:
        data = json.loads(response.read().decode())
        print("Your exact Ollama Model IDs are:")
        for model in data['data']:
            print(f" -> {model['id']}")
except Exception as e:
    print(f"Could not connect to Ollama: {e}")
