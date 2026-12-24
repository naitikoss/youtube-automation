# pip install requests python-dotenv
import os, requests
from dotenv import load_dotenv

load_dotenv()
r = requests.get(
    "https://freesound.org/apiv2/search/text/",
    params={"query": "rain", "token": os.environ["FREESOUND_API_KEY"],
            "fields": "id,name,license,previews", "page_size": 3},
    timeout=15,
)
print(r.status_code)
print(r.json())