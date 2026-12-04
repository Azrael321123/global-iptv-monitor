
import urllib.request
import json
import re
import os
from datetime import datetime, timezone

# SETTINGS
PLAYLIST_URL = "https://iptv-org.github.io/iptv/index.m3u"
MAX_CHECKS = 1000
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
    country = ""
    group = ""

    for line in data.splitlines():
        line = line.strip()

        if line.startswith("#EXTINF"):
            parts = line.split(",", 1)
            name = parts[-1].strip() if len(parts) > 1 else "Unknown"

            country_match = re.search(r'tvg-country="([^"]*)"', line)
            group_match = re.search(r'group-title="([^"]*)"', line)

            country = country_match.group(1) if country_match else ""
            group = group_match.group(1) if group_match else ""

        elif line.startswith("http") and name:
            channels.append({
                "name": name,
                "url": line,
                "country": country,
                "group": group
            })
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

        return {
            **channel,
            "status": "ONLINE",
            "quality": "UNKNOWN"
        }

    except Exception as error:
        return {
            **channel,
            "status": "OFFLINE",
            "quality": "UNKNOWN",
            "error": str(error)
        }

def main():
    print("GLOBAL IPTV MONITOR STARTED")
    print("Downloading playlist...")

    playlist = fetch(PLAYLIST_URL)
    channels = parse_playlist(playlist)

    print("Total channels found:", len(channels))

    results = []

    for index, channel in enumerate(channels[:MAX_CHECKS], 1):
        result = check_stream(channel)
        results.append(result)

        print(
            f'{index}/{min(len(channels), MAX_CHECKS)} | '
            f'{result["name"]} | '
            f'{result["status"]} | '
            f'{result["quality"]}'
        )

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

    with open("monitor_report.json", "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    with open("Global_IPTV_HD_FHD.m3u", "w", encoding="utf-8") as file:
        file.write("#EXTM3U\n")

        for channel in selected:
            file.write(
                f'#EXTINF:-1 group-title="{channel["country"]}",'
                f'{channel["name"]}\n'
            )
            file.write(channel["url"] + "\n")

    print("\n========== FINAL REPORT ==========")
    print("Checked:", len(results))
    print("Online:", len(online))
    print("Offline:", len(offline))
    print("HD and Full HD:", len(selected))
    print("Saved: monitor_report.json")
    print("Saved: Global_IPTV_HD_FHD.m3u")
    print("IPTV MONITOR FINISHED")

if __name__ == "__main__":
    main()

