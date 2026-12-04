
import urllib.request
import urllib.error
import re
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

# ==================================
# IPTV MONITOR SETTINGS
# ==================================

PLAYLIST_URL = "https://iptv-org.github.io/iptv/index.m3u"

MAX_CHECKS = 1000
MAX_WORKERS = 50
TIMEOUT = 10
MAX_BYTES = 256 * 1024

USER_AGENT = "Mozilla/5.0 IPTV-Monitor/2.0"

# ==================================
# DOWNLOAD SOURCE PLAYLIST
# ==================================

def fetch_playlist():

    request = urllib.request.Request(
        PLAYLIST_URL,
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="ignore")


# ==================================
# PARSE CHANNELS
# ==================================

def parse_playlist(content):

    channels = []
    pending = None

    for line in content.splitlines():

        line = line.strip()

        if line.startswith("#EXTINF:"):

            name = line.split(",", 1)[-1].strip()

            country_match = re.search(
                r'tvg-country="([^"]*)"', line
            )

            group_match = re.search(
                r'group-title="([^"]*)"', line
            )

            country = (
                country_match.group(1)
                if country_match else
                group_match.group(1)
                if group_match else "Unknown"
            )

            pending = {
                "name": name or "Unknown channel",
                "country": country
            }

        elif line and not line.startswith("#") and pending:

            if line.startswith(("http://", "https://")):

                channels.append({
                    "name": pending["name"],
                    "country": pending["country"],
                    "url": line
                })

            pending = None

    return channels


# ==================================
# CHECK STREAM
# ==================================

def check_stream(channel):

    url = channel["url"]

    result = {
        "name": channel["name"],
        "country": channel["country"],
        "url": url,
        "status": "OFFLINE",
        "quality": "UNKNOWN"
    }

    try:

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Range": "bytes=0-262143"
            }
        )

        with urllib.request.urlopen(
            request,
            timeout=TIMEOUT
        ) as response:

            status = response.status
            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            data = response.read(MAX_BYTES)

        if status not in (200, 206):
            return result

        if not data:
            return result

        lower_data = data[:1000].lower()

        if "text/html" in content_type:
            return result

        if (
            b"<html" in lower_data
            or b"<!doctype html" in lower_data
        ):
            return result

        text_data = data.decode(
            "utf-8", errors="ignore"
        )

        if "#EXTM3U" in text_data[:1000]:

            result["status"] = "ONLINE"

            resolutions = re.findall(
                r"RESOLUTION=\d+x(\d+)",
                text_data
            )

            if resolutions:

                height = max(
                    int(value) for value in resolutions
                )

                if height >= 2160:
                    result["quality"] = "4K"

                elif height >= 1080:
                    result["quality"] = "FULL HD"

                elif height >= 720:
                    result["quality"] = "HD"

            return result

        if (
            content_type.startswith("video/")
            or content_type.startswith("audio/")
            or "application/octet-stream" in content_type
            or data[:1] == b"\x47"
            or b"ftyp" in data[:20]
        ):

            result["status"] = "ONLINE"

        return result

    except Exception:
        return result


# ==================================
# SAVE M3U FILE
# ==================================

def save_m3u(filename, channels):

    with open(filename, "w", encoding="utf-8") as file:

        file.write("#EXTM3U\n")

        for channel in channels:

            name = channel["name"].replace('"', "'")
            country = channel["country"].replace('"', "'")

            file.write(
                f'#EXTINF:-1 group-title="{country}",{name}\n'
            )

            file.write(channel["url"] + "\n")


# ==================================
# MAIN
# ==================================

def main():

    start = time.time()

    print("Downloading IPTV playlist...")

    content = fetch_playlist()

    channels = parse_playlist(content)

    print("Total channels found:", len(channels))

    selected = channels[:MAX_CHECKS]

    print("Starting parallel monitoring...")
    print("Channels to check:", len(selected))
    print("Workers:", MAX_WORKERS)

    results = []

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(check_stream, channel): index
            for index, channel in enumerate(selected)
        }

        completed = 0

        for future in as_completed(futures):

            index = futures[future]

            try:
                result = future.result()

            except Exception:
                result = {
                    "name": selected[index]["name"],
                    "country": selected[index]["country"],
                    "url": selected[index]["url"],
                    "status": "OFFLINE",
                    "quality": "UNKNOWN"
                }

            result["index"] = index
            results.append(result)

            completed += 1

            if completed % 25 == 0 or completed == len(selected):
                print(
                    f"Progress: {completed}/{len(selected)}"
                )

    results.sort(key=lambda item: item["index"])

    online = [
        item for item in results
        if item["status"] == "ONLINE"
    ]

    offline = [
        item for item in results
        if item["status"] == "OFFLINE"
    ]

    hd_fhd = [
        item for item in online
        if item["quality"] in ("HD", "FULL HD", "4K")
    ]

    # Remove internal index from report
    for item in results:
        item.pop("index", None)

    # Save HD / Full HD / 4K playlist
    save_m3u(
        "Global_IPTV_HD_FHD.m3u",
        hd_fhd
    )

    # Save all online channels
    save_m3u(
        "Global_IPTV_ONLINE.m3u",
        online
    )

    # Save JSON report
    report = {
        "total_channels_found": len(channels),
        "checked": len(results),
        "online": len(online),
        "offline": len(offline),
        "hd_full_hd_4k": len(hd_fhd),
        "channels": results
    }

    with open(
        "monitor_report.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2
        )

    elapsed = round(time.time() - start, 2)

    print("\n========== RESULTS ==========")
    print("Total channels found:", len(channels))
    print("Checked:", len(results))
    print("Online:", len(online))
    print("Offline:", len(offline))
    print("HD and Full HD:", len(hd_fhd))
    print("Time:", elapsed, "seconds")

    print("\nFiles created:")
    print("Global_IPTV_HD_FHD.m3u")
    print("Global_IPTV_ONLINE.m3u")
    print("monitor_report.json")

    print("\nIPTV MONITOR FINISHED")


if __name__ == "__main__":
    main()

