
import urllib.request
import json
import re
import os
from datetime import datetime, timezone

PLAYLIST_URL = "https://iptv-org.github.io/iptv/index.m3u"
MAX_CHECKS = 30
TIMEOUT = 15

def fetch(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read(500000).decode("utf-8", errors="ignore")

def parse_playlist(data):
    channels = []
    name = None

    for line in data.splitlines():
        line = line.strip()

        if line.startswith("#EXTINF"):
            parts = line.split(",", 1)
            name = parts[-1].strip() if len(parts) > 1 else "Unknown"

        elif line.startswith("http") and name:
            channels.append({"name": name, "url": line})
            name = None

    return channels

def check_stream(channel):
    try:
        data = fetch(channel["url"])

        if "#EXTM3U" in data:
            resolutions = re.findall(
                r'RESOLUTION=\d+x(\d+)', data
            )
            height = max(map(int, resolutions)) if resolutions else 0

            if height >= 1080:
                quality = "FULL HD"
            elif height >= 720:
                quality = "HD"
            else:
                quality = "UNKNOWN"

            return {
                **channel,
                "status": "ONLINE",
                "quality": quality
            }

        return {**channel, "status": "ONLINE", "quality": "UNKNOWN"}

    except Exception:
        return {
            **channel,
            "status": "OFFLINE",
            "quality": "UNKNOWN"
        }

def main():
    print("Downloading IPTV playlist...")
    playlist = fetch(PLAYLIST_URL)
    channels = parse_playlist(playlist)

    print("Total channels found:", len(channels))

    results = []
    for channel in channels[:MAX_CHECKS]:
        result = check_stream(channel)
        results.append(result)
        print(result["name"], result["status"], result["quality"])

    online = [x for x in results if x["status"] == "ONLINE"]
    offline = [x for x in results if x["status"] == "OFFLINE"]
    selected = [
        x for x in online
        if x["quality"] in ("HD", "FULL HD")
    ]

    report = {
        "checked": len(results),
        "online": len(online),
        "offline": len(offline),
        "hd_full_hd": len(selected),
        "updated": datetime.now(timezone.utc).isoformat(),
        "results": results
    }

    with open("monitor_report.json", "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    with open("Global_IPTV_HD_FHD.m3u", "w") as f:
        f.write("#EXTM3U\n")
        for channel in selected:
            f.write(f'#EXTINF:-1,{channel["name"]}\n')
            f.write(channel["url"] + "\n")

    print("Checked:", len(results))
    print("Online:", len(online))
    print("Offline:", len(offline))
    print("HD and Full HD:", len(selected))
    print("IPTV MONITOR FINISHED")

if __name__ == "__main__":
    main()

