import os, requests
from dotenv import load_dotenv
from langchain_core.tools import tool

load_dotenv()

@tool
def search_sounds(query: str, max_seconds: int = 30) -> list:
    """Search Freesound. Returns sounds with preview URL and license."""
    r = requests.get(
        "https://freesound.org/apiv2/search/text/",
        params={
            "query": query,
            "filter": f'duration:[0 TO {max_seconds}] license:"Creative Commons 0"',
            "fields": "id,name,duration,license,username,previews",
            "page_size": 5,
            "token": os.environ["FREESOUND_API_KEY"],
        },
        timeout=15,
    )
    r.raise_for_status()
    return [
        {"id": s["id"], "name": s["name"], "duration": s["duration"],
         "author": s["username"], "license": s["license"],
         "url": s["previews"]["preview-hq-mp3"]}
        for s in r.json()["results"]
    ]

@tool
def download_sound(url: str, sound_id: int) -> str:
    """Download a Freesound preview MP3 and return its file path."""
    os.makedirs("sounds", exist_ok=True)
    path = f"sounds/{sound_id}.mp3"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    with open(path, "wb") as f:
        f.write(r.content)
    return path
if __name__ == "__main__":
    query=input("Enter a sound query: ")
    results = search_sounds.invoke({"query": query})
    print("Mile:", len(results))
    for s in results:
        print(s["id"], s["name"], s["duration"])

    if results:
        path = download_sound.invoke({"url": results[0]["url"], "sound_id": results[0]["id"]})
        print("Saved:", os.path.abspath(path))