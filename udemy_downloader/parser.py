import logging
import re
from pathlib import Path

import m3u8
import yt_dlp
from pathvalidate import sanitize_filename

from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.Session import Session

# asset_type -> (key in download_urls, parsed asset type)
DOWNLOADABLE_ASSETS = {
    "e-book": ("E-Book", "ebook"),
    "file": ("File", "file"),
    "presentation": ("Presentation", "presentation"),
    "audio": ("Audio", "audio"),
}

HEIGHT_TO_WIDTH = {
    "2160": "3840",
    "1440": "2560",
    "1080": "1920",
    "720": "1280",
    "480": "854",
    "360": "640",
    "240": "426",
}


def strip_media_license_tokens(data):
    """Return a copy of api data without media_license_token fields so caches on disk don't store tokens."""
    if isinstance(data, dict):
        return {k: strip_media_license_tokens(v) for k, v in data.items() if k != "media_license_token"}
    if isinstance(data, list):
        return [strip_media_license_tokens(item) for item in data]
    return data


def upgrade_parsed_data(parsed_data: dict) -> dict:
    """Normalize older saved _udemy.json files where the slug was under 'course_title' and title under 'title'."""
    if "course_slug" not in parsed_data:
        parsed_data["course_slug"] = parsed_data.get("course_title")
        parsed_data["course_title"] = parsed_data.get("title")
    parsed_data.pop("title", None)
    parsed_data.pop("bearer_token", None)
    return parsed_data


def extract_download(
    asset: dict,
    lecture_counter: int,
    url_key: str,
    asset_type: str,
    title: str | None = None,
    logger: logging.Logger | None = None,
) -> list[dict]:
    """Extract a downloadable asset; url_key is its key in download_urls (e.g. File, E-Book)."""
    log = logger or logging.getLogger(LOGGER_NAME)
    download_urls = asset.get("download_urls")
    if not download_urls or not isinstance(download_urls, dict):
        return []
    filename = asset.get("filename") or str(asset.get("id"))
    urls = download_urls.get(url_key) or []
    download_url = urls[0].get("file") if urls and isinstance(urls[0], dict) else None
    if not download_url:
        log.warning(f"Asset '{filename}' has no download url, skipping it")
        return []
    entry: dict = {
        "type": asset_type,
        "filename": f"{lecture_counter:03d} {filename}",
        "extension": filename.rsplit(".", 1)[-1] if "." in filename else "",
        "download_url": download_url,
        "id": asset.get("id"),
    }
    if title is not None:
        entry["title"] = title
    return [entry]


def extract_supplementary_assets(
    supp_assets: list,
    lecture_counter: int,
    logger: logging.Logger | None = None,
) -> list[dict]:
    extracted: list[dict] = []
    for entry in supp_assets:
        if not isinstance(entry, dict):
            continue
        title = sanitize_filename(entry.get("title") or "Untitled asset")
        asset_type = (entry.get("asset_type") or "").lower()
        if asset_type == "file":
            extracted.extend(extract_download(entry, lecture_counter, "File", "file", title, logger=logger))
        elif asset_type == "sourcecode":
            extracted.extend(
                extract_download(entry, lecture_counter, "SourceCode", "source_code", title, logger=logger)
            )
        elif asset_type == "externallink":
            extracted.append(
                {
                    "type": "external_link",
                    "title": title,
                    "filename": f"{lecture_counter:03d} " + (entry.get("filename") or "link"),
                    "extension": "txt",
                    "download_url": entry.get("external_url"),
                    "id": entry.get("id"),
                }
            )
    return extracted


def extract_article(asset: dict, asset_id) -> list[dict]:
    return [
        {
            "type": "article",
            "body": asset.get("body"),
            "extension": "html",
            "id": asset_id,
        }
    ]


def extract_subtitles(tracks, logger: logging.Logger | None = None) -> list[dict]:
    log = logger or logging.getLogger(LOGGER_NAME)
    extracted: list[dict] = []
    if tracks and isinstance(tracks, list):
        for track in tracks:
            if not isinstance(track, dict):
                continue
            if track.get("_class") != "caption":
                continue
            download_url = track.get("url")
            if not download_url or not isinstance(download_url, str):
                continue
            locale_id = track.get("locale_id")
            lang = track.get("language") or track.get("srclang") or track.get("label")
            if not lang and locale_id:
                lang = locale_id.split("_")[0]
            if not lang:
                log.debug("Skipping a caption track without a language")
                continue
            ext = "vtt" if "vtt" in download_url.rsplit(".", 1)[-1] else "srt"
            extracted.append(
                {
                    "type": "subtitle",
                    "language": lang,
                    "extension": ext,
                    "download_url": download_url,
                }
            )
    return extracted


def extract_m3u8(
    session: Session,
    url: str,
    hls_temp_dir: Path,
    logger: logging.Logger | None = None,
) -> list[dict]:
    """Extract HLS streams from an m3u8 master playlist."""
    log = logger or logging.getLogger(LOGGER_NAME)
    asset_id_re = re.compile(r"assets/(?P<id>\d+)/")
    extracted: list[dict] = []

    match = asset_id_re.search(url or "")
    asset_id = match.group("id") if match else None
    if not asset_id:
        log.warning(f"Could not find the asset id in the HLS url, skipping it: {url}")
        return []

    hls_temp_dir.mkdir(parents=True, exist_ok=True)
    m3u8_path = hls_temp_dir / f"index_{asset_id}.m3u8"

    try:
        r = session._get(url)
        r.raise_for_status()
        raw_data = r.text

        with open(m3u8_path, "w", encoding="utf8") as f:
            f.write(r.text)

        m3u8_object = m3u8.loads(raw_data)
        seen = set()
        for pl in m3u8_object.playlists:
            resolution = pl.stream_info.resolution
            codecs = pl.stream_info.codecs
            if not resolution or not codecs:
                continue
            width, height = resolution
            if height in seen:
                continue

            playlist_path = hls_temp_dir / f"index_{asset_id}_{width}x{height}.m3u8"
            with open(playlist_path, "w", encoding="utf8") as f:
                r = session._get(pl.uri)
                r.raise_for_status()
                f.write(r.text)

            seen.add(height)
            extracted.append(
                {
                    "type": "hls",
                    "height": height,
                    "width": width,
                    "extension": "mp4",
                    "download_url": playlist_path.as_uri(),
                }
            )
    except Exception as error:
        log.error(f"Udemy Says : '{error}' while fetching hls streams..")
    return extracted


def extract_mpd(url: str, logger: logging.Logger | None = None) -> list[dict]:
    """Extract DASH streams from an MPD manifest."""
    log = logger or logging.getLogger(LOGGER_NAME)
    extracted: list[dict] = []
    try:
        ytdl = yt_dlp.YoutubeDL(
            {
                "quiet": True,
                "no_warnings": True,
                "allow_unplayable_formats": True,
                "enable_file_urls": True,
            }
        )
        results = ytdl.extract_info(url, download=False, force_generic_extractor=True)
        formats = results.get("formats", [])
        best_audio = next(
            (f for f in formats if f["acodec"] != "none" and f["vcodec"] == "none"),
            None,
        )
        # some lectures are silent and have no audio track at all (#303), so only the video is downloaded
        audio_format_id = best_audio.get("format_id") if best_audio else None
        if not audio_format_id:
            log.debug("No audio track found in MPD, the lecture will be video only")

        # for each resolution, use only the highest bitrate video-only format
        best_by_height: dict = {}
        for fmt in formats:
            if fmt["vcodec"] == "none" or fmt["acodec"] != "none":
                continue
            height = fmt.get("height")
            tbr = round(fmt.get("tbr") or 0)
            if height in best_by_height and best_by_height[height]["tbr"] >= tbr:
                continue
            best_by_height[height] = {
                "type": "dash",
                "height": str(height),
                "width": str(fmt.get("width")),
                "format_id": ",".join(x for x in (fmt.get("format_id"), audio_format_id) if x),
                "extension": fmt.get("ext"),
                "download_url": url,
                "tbr": tbr,
            }
        extracted = list(best_by_height.values())
    except Exception:
        log.exception("Error fetching MPD streams")

    return extracted


def extract_sources(
    sources,
    skip_hls: bool,
    session: Session | None,
    hls_temp_dir: Path,
    logger: logging.Logger | None = None,
) -> list[dict]:
    log = logger or logging.getLogger(LOGGER_NAME)
    extracted: list[dict] = []
    if sources and isinstance(sources, list):
        for source in sources:
            if not isinstance(source, dict):
                continue
            label = source.get("label")
            download_url = source.get("file")
            if not download_url:
                continue
            if isinstance(label, str) and label.lower() == "audio":
                continue
            if source.get("type") == "application/x-mpegURL" or "m3u8" in download_url:
                # an HLS playlist isn't ranked by its own label (e.g. "Auto") but by the resolutions inside it
                if not skip_hls and session is not None:
                    out = extract_m3u8(session, download_url, hls_temp_dir, logger=log)
                    if out:
                        extracted.extend(out)
                continue
            # the label is the height ("360", "1080", ...); "Auto" or a missing label can't be ranked by height
            if not (isinstance(label, str) and label.isdigit()):
                log.debug("Skipping video source %r because its height isn't a number", label)
                continue
            height = label
            width = HEIGHT_TO_WIDTH.get(height, "256")
            media_type = source.get("type") or ""
            extracted.append(
                {
                    "type": "video",
                    "height": height,
                    "width": width,
                    "extension": media_type.replace("video/", ""),
                    "download_url": download_url,
                }
            )
    return extracted


def extract_media_sources(sources: list, logger: logging.Logger | None = None) -> list[dict]:
    extracted: list[dict] = []
    if sources and isinstance(sources, list):
        for source in sources:
            if not isinstance(source, dict):
                continue
            if source.get("type") == "application/dash+xml":
                out = extract_mpd(source.get("src"), logger=logger)
                if out:
                    extracted.extend(out)
    return extracted


def parse_lecture(
    lecture: dict,
    *,
    skip_hls: bool,
    session: Session | None,
    hls_temp_dir: Path,
    logger: logging.Logger | None = None,
) -> dict:
    """Parse a raw curriculum lecture entry into a normalized dict without modifying the input."""
    log = logger or logging.getLogger(LOGGER_NAME)
    assets: list[dict] = []

    index = lecture.get("index")
    lecture_data = lecture.get("data") or {}
    asset = lecture_data.get("asset")
    supp_assets = lecture_data.get("supplementary_assets")

    if isinstance(asset, dict):
        asset_type = (asset.get("asset_type") or asset.get("assetType") or "").lower()
        if asset_type == "article":
            assets.extend(extract_article(asset, index))
        elif asset_type == "video":
            pass
        elif asset_type in DOWNLOADABLE_ASSETS:
            url_key, download_type = DOWNLOADABLE_ASSETS[asset_type]
            assets.extend(extract_download(asset, index, url_key, download_type, logger=log))
        else:
            log.warning(f"Unknown asset type: {asset_type}")

        if isinstance(supp_assets, list) and supp_assets:
            assets.extend(extract_supplementary_assets(supp_assets, index, logger=log))

    # copy without "data" so callers' input dicts are never mutated
    base = {k: v for k, v in lecture.items() if k != "data"}
    base["assets"] = assets
    base["assets_count"] = len(assets)

    if asset is None:
        return {
            **base,
            "asset_id": lecture_data.get("id"),
            "type": lecture_data.get("type"),
        }

    common = {
        **base,
        "asset_id": asset.get("id"),
        "type": asset.get("asset_type"),
    }

    stream_urls = asset.get("stream_urls")
    if stream_urls is not None:
        if isinstance(stream_urls, dict) and stream_urls:
            sources = extract_sources(stream_urls.get("Video"), skip_hls, session, hls_temp_dir, logger=log)
            subtitles = extract_subtitles(asset.get("captions"), logger=log)
            return {
                **common,
                "sources": sources,
                "subtitles": subtitles,
                "subtitle_count": len(subtitles),
                "sources_count": len(sources),
                "is_encrypted": False,
            }
    else:
        media_sources = asset.get("media_sources")
        if isinstance(media_sources, list) and media_sources:
            sources = extract_media_sources(media_sources, logger=log)
            subtitles = extract_subtitles(asset.get("captions"), logger=log)
            return {
                **common,
                "video_sources": sources,
                "subtitles": subtitles,
                "subtitle_count": len(subtitles),
                "sources_count": len(sources),
                "is_encrypted": True,
            }

    return {
        **common,
        "html_content": asset.get("body"),
        "extension": "html",
        "subtitle_count": 0,
        "sources_count": 0,
        "is_encrypted": False,
    }


def parse_course_data(
    course_data: dict,
    *,
    course_id: int | str | None,
    course_title: str | None,
    course_slug: str | None,
    portal_name: str | None,
    use_continuous_lecture_numbers: bool = False,
    logger: logging.Logger | None = None,
) -> dict:
    """Group raw curriculum items into chapters and lectures."""
    log = logger or logging.getLogger(LOGGER_NAME)
    parsed_data: dict = {
        "course_id": course_id,
        "course_title": course_title,
        "course_slug": course_slug,
        "chapters": [],
        "portal_name": portal_name,
    }
    chapter_index_counter = -1
    course = course_data.get("results")

    if course:
        log.info("> Processing course data, this may take a minute. ")
        lecture_counter = 0
        lectures: list[dict] = []

        for position, entry in enumerate(course, 1):
            clazz = entry.get("_class")

            if clazz == "chapter":
                chapter_id = entry.get("id")
                if chapter_id is not None and any(c["chapter_id"] == chapter_id for c in parsed_data["chapters"]):
                    log.debug(f"Skipping duplicate chapter at position {position}")
                    continue

                if not use_continuous_lecture_numbers:
                    lecture_counter = 0
                lectures = []

                chapter_index = entry.get("object_index") or len(parsed_data["chapters"]) + 1
                chapter_title = f"{chapter_index:02d} - " + sanitize_filename(
                    entry.get("title") or "Untitled chapter"
                )

                parsed_data["chapters"].append(
                    {
                        "chapter_title": chapter_title,
                        "chapter_id": chapter_id,
                        "chapter_index": chapter_index,
                        "lectures": [],
                    }
                )
                chapter_index_counter += 1
            elif clazz in ("lecture", "quiz", "practice", "role-play"):
                lecture_counter += 1
                lecture_id = entry.get("id")
                if not parsed_data["chapters"]:
                    # dummy chapter to handle courses whose curriculum starts without a chapter entry
                    chapter_index = entry.get("object_index") or 1
                    chapter_title = f"{chapter_index:02d} - " + sanitize_filename(entry.get("title") or "Untitled")
                    parsed_data["chapters"].append(
                        {
                            "chapter_title": chapter_title,
                            "chapter_id": lecture_id,
                            "chapter_index": chapter_index,
                            "lectures": [],
                        }
                    )
                    chapter_index_counter += 1
                if lecture_id:
                    log.debug(f"Processing {position} of {len(course)}")
                    lecture_index = entry.get("object_index")
                    lecture_title = f"{lecture_counter:03d} " + sanitize_filename(entry.get("title") or "Untitled")
                    lectures.append(
                        {
                            "index": lecture_counter,
                            "lecture_index": lecture_index,
                            "lecture_title": lecture_title,
                            "_class": clazz,
                            "id": lecture_id,
                            "data": entry,
                        }
                    )
                else:
                    log.debug(f"{clazz.capitalize()}: ID is None, skipping")
            else:
                log.debug(f"Skipping '{clazz}' at position {position}")
                continue

            if parsed_data["chapters"]:
                parsed_data["chapters"][chapter_index_counter]["lectures"] = lectures
                parsed_data["chapters"][chapter_index_counter]["lecture_count"] = len(lectures)

        parsed_data["total_chapters"] = len(parsed_data["chapters"])
        parsed_data["total_lectures"] = sum(
            entry.get("lecture_count", 0) for entry in parsed_data["chapters"] if entry
        )

    return parsed_data
