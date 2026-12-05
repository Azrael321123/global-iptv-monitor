

import urllib.request
import re
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

# =====================================
# SETTINGS
# =====================================

MAX_CHECKS = 1000
MAX_WORKERS = 50
TIMEOUT = 10
MAX_BYTES = 256 * 1024

SOURCES_FILE = "sources.json"
USER_AGENT = "Mozilla/5.0 Global-IPTV-Monitor/3.0"

# =====================================
# DOWNLOAD SOURCE
# =====================================

def download(url, timeout=30):

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(
        request, timeout=timeout
    ) as response:

        return response.read().decode(
            "utf-8", errors="ignore"
        )


# =====================================
# LOAD SOURCES
# =====================================

def load_sources():

    with open(
        SOURCES_FILE, "r", encoding="utf-8"
    ) as file:

        config = json.load(file)

    return [
        source for source in config["sources"]
        if source.get("enabled", False)
    ]


# =====================================
# PARSE M3U
# =====================================

def parse_m3u(content, source_name):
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
                if country_match else "Unknown"
            )

            category = (
                group_match.group(1)
                if group_match else "Uncategorized"
            )

            pending = {
                "name": name or "Unknown channel",
                "country": country,
                "category": category,
                "source": source_name
            }

        elif line and not line.startswith("#") and pending:
            if line.startswith(("http://", "https://")):
                channels.append({
                    **pending,
                    "url": line
                })
            pending = None

    return channels

# =====================================
# COLLECT ALL SOURCES
# =====================================

def collect_channels():

    sources = load_sources()
    all_channels = []

    print("Sources enabled:", len(sources))

    for source in sources:

        name = source["name"]
        url = source["url"]

        print("Downloading:", name)

        try:

            content = download(url)

            found = parse_m3u(content, name)

            all_channels.extend(found)

            print(
                name, "- channels found:", len(found)
            )

        except Exception as error:

            print(
                "Source failed:", name, str(error)
            )

    # Remove duplicate stream URLs
    unique = {}
    for channel in all_channels:

        key = channel["url"].strip().rstrip("/")

        if key not in unique:
            unique[key] = channel

    channels = list(unique.values())

    print("Unique channels:", len(channels))

    return channels


# =====================================
# CHECK STREAM
# =====================================

def check_stream(channel):

    result = {
        **channel,
        "status": "OFFLINE",
        "quality": "UNKNOWN"
    }

    try:

        request = urllib.request.Request(
            channel["url"],
            headers={
                "User-Agent": USER_AGENT,
                "Range": "bytes=0-262143"
            }
        )

        with urllib.request.urlopen(
            request, timeout=TIMEOUT
        ) as response:

            status = response.status
            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            data = response.read(MAX_BYTES)

        if status not in (200, 206) or not data:
            return result

        lower = data[:1000].lower()

        if (
            "text/html" in content_type
            or b"<html" in lower
            or b"<!doctype html" in lower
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


# =====================================
# SAVE M3U
# =====================================

def save_m3u(filename, channels):

    with open(
        filename, "w", encoding="utf-8"
    ) as file:

        file.write("#EXTM3U\n")

        for channel in channels:

            name = channel["name"].replace('"', "'")
            country = channel["country"].replace('"', "'")

            file.write(
                f'#EXTINF:-1 group-title="{country}",{name}\n'
            )

            file.write(channel["url"] + "\n")


# =====================================
# MAIN
# =====================================

def main():

    start = time.time()

    print("GLOBAL IPTV MONITOR STARTED")

    channels = collect_channels()

    selected = channels[:MAX_CHECKS]

    print("Channels to check:", len(selected))
    print("Parallel workers:", MAX_WORKERS)

    results = []

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = [
            executor.submit(check_stream, channel)
            for channel in selected
        ]

        completed = 0

        for future in as_completed(futures):

            try:
                results.append(future.result())

            except Exception:
                pass

            completed += 1

            if completed % 25 == 0 or completed == len(futures):

                print(
                    f"Progress: {completed}/{len(futures)}"
                )

    online = [
        item for item in results
        if item["status"] == "ONLINE"
    ]

    offline = [
        item for item in results
        if item["status"] == "OFFLINE"
    ]

    hd_channels = [
        item for item in online
        if item["quality"] in (
            "HD", "FULL HD", "4K"
        )
    ]

    save_m3u(
        "Global_IPTV_HD_FHD.m3u",
        hd_channels
    )

    save_m3u(
        "Global_IPTV_ONLINE.m3u",
        online
    )

    report = {
        "sources": len(load_sources()),
        "total_unique_channels": len(channels),
        "checked": len(results),
        "online": len(online),
        "offline": len(offline),
        "hd_full_hd_4k": len(hd_channels),
        "channels": results
    }

    with open(
        "monitor_report.json",
        "w", encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2
        )

    elapsed = round(time.time() - start, 2)

    print("\n========== RESULTS ==========")
    print("Sources:", len(load_sources()))
    print("Unique channels:", len(channels))
    print("Checked:", len(results))
    print("Online:", len(online))
    print("Offline:", len(offline))
    print("HD and Full HD:", len(hd_channels))
    print("Time:", elapsed, "seconds")

    print("\nIPTV MONITOR FINISHED")


if __name__ == "__main__":
    main()
