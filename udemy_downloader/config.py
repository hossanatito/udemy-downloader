from dataclasses import dataclass
from pathlib import Path


@dataclass
class DownloadConfig:
    course_url: str
    bearer_token: str | None = None
    browser: str | None = None
    is_subscription_course: bool = False
    skip_hls: bool = False
    download_assets: bool = False
    lang: str | None = None
    download_captions: bool = False
    download_quizzes: bool = False
    skip_lectures: bool = False
    quality: int | None = None
    keep_vtt: bool = False
    concurrent_downloads: int = 1
    load_from_file: bool = False
    save_to_file: bool = False
    info: bool = False
    use_h265: bool = False
    h265_crf: int = 28
    h265_preset: str = "medium"
    use_nvenc: bool = False
    log_level_str: str = "INFO"
    id_as_course_name: bool = False
    out: str | None = None
    use_continuous_lecture_numbers: bool = False
    chapter_filter_raw: str | None = None
    device: str | None = None
    assume_yes: bool = False
    base_dir: Path | str | None = None


@dataclass
class AppPaths:
    """All workspace paths derived from a single base directory."""

    base_dir: Path
    devices_dir: Path
    download_dir: Path
    saved_dir: Path
    log_dir: Path
    temp_dir: Path
    key_file_path: Path
    cookies_path: Path

    @classmethod
    def from_base(cls, base_dir: Path | str | None = None, out: str | None = None) -> "AppPaths":
        root = Path(base_dir) if base_dir is not None else Path.cwd()
        download_dir = Path(out) if out else root / "downloads"
        return cls(
            base_dir=root,
            devices_dir=root / "devices",
            download_dir=download_dir,
            saved_dir=root / "saved",
            log_dir=root / "logs",
            temp_dir=root / "temp",
            key_file_path=root / "keyfile.json",
            cookies_path=root / "cookies.txt",
        )
