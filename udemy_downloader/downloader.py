import logging
import os
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from pathvalidate import sanitize_filename

from udemy_downloader.api import UdemyAPI
from udemy_downloader.config import DownloadConfig
from udemy_downloader.constants import (
    AMF_QUALITY,
    FFMPEG_COMMENT,
    GPU_H265_ENCODERS,
    LICENSE_URL,
    LOGGER_NAME,
    NVENC_PRESETS,
    QSV_PRESETS,
)
from udemy_downloader.control import NO_WINDOW, current_control
from udemy_downloader.errors import Cancelled
from udemy_downloader.events import Activity
from udemy_downloader.progress import YTDLP_PROGRESS_ARGS
from udemy_downloader.utils import download_aria, extract_pssh, fix_empty_saiz, is_downloaded, run_logged
from udemy_downloader.vtt_to_srt import convert


def gpu_encoder_works(ffmpeg: str, encoder: str) -> bool:
    """Encode one tiny frame to see if this PC's graphics card and driver can use the encoder."""
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=256x256:d=0.1",
        "-frames:v",
        "1",
        "-c:v",
        encoder,
        "-f",
        "null",
        "-",
    ]
    try:
        result = subprocess.run(
            command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, creationflags=NO_WINDOW
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def pick_h265_encoder(ffmpeg: str, logger: logging.Logger) -> str:
    """The first graphics card H.265 encoder that works (NVIDIA, Intel, AMD), or libx265 if none does."""
    for name, encoder in GPU_H265_ENCODERS.items():
        if gpu_encoder_works(ffmpeg, encoder):
            logger.info("      > Encoding H.265 with the graphics card (%s)", encoder)
            return name
    logger.info("      > No graphics card encoder for H.265 works here, encoding with libx265")
    return "libx265"


class MediaDownloader:
    def __init__(
        self,
        config: DownloadConfig,
        api: UdemyAPI | None,
        keys: dict[str, str],
        save_keys: Callable[[], None],
        *,
        device=None,
        cdm=None,
        logger: logging.Logger | None = None,
    ):
        self.config = config
        self.api = api
        self.keys = keys
        self.save_keys = save_keys
        self.device = device
        self.cdm = cdm
        self.logger = logger or logging.getLogger(LOGGER_NAME)
        # choosing an encoder (nvenc only encodes h265 here) implies h265
        self.use_h265 = config.use_h265 or config.use_nvenc or config.h265_encoder != "libx265"
        self._h265_encoder: str | None = None
        self._encoder_lock = threading.Lock()

    @property
    def h265_encoder(self) -> str:
        """libx265, nvenc, qsv or amf. With auto, found by a test encode the first time it's needed."""
        if self._h265_encoder is None:
            with self._encoder_lock:
                if self._h265_encoder is None:
                    choice = "nvenc" if self.config.use_nvenc else self.config.h265_encoder
                    if choice == "auto":
                        choice = pick_h265_encoder(self.config.ffmpeg_path, self.logger)
                    self._h265_encoder = choice
        return self._h265_encoder

    def ytdlp_command(self) -> list[str]:
        """Start of a yt-dlp command that downloads with aria2c and prints its progress one line at a time."""
        command = [self.config.ytdlp_path, *YTDLP_PROGRESS_ARGS]
        if self.config.ffmpeg_path != "ffmpeg":
            command += ["--ffmpeg-location", self.config.ffmpeg_path]
        if self.config.max_download_rate:
            command += ["--limit-rate", self.config.max_download_rate]
        return command

    def ytdlp_env(self) -> dict[str, str] | None:
        """yt-dlp only looks for aria2c on PATH, so a bundled aria2c's folder goes first on it (for DRM tracks)."""
        if self.config.aria2c_path == "aria2c":
            return None
        env = dict(os.environ)
        env["PATH"] = os.pathsep.join([str(Path(self.config.aria2c_path).parent), env.get("PATH", "")])
        return env

    def ffmpeg_prefix(self) -> list[str]:
        """Start of an ffmpeg command: lower priority off Windows, and GPU decoding with NVENC."""
        command = [] if os.name == "nt" else ["nice", "-n", "7"]
        command += [self.config.ffmpeg_path]
        if self.use_h265 and self.config.use_nvenc:
            command += ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda"]
        return command

    def h265_args(self) -> list[str]:
        """ffmpeg video encoder arguments for H.265 with libx265 or a graphics card encoder."""
        crf = str(self.config.h265_crf)
        preset = self.config.h265_preset
        if self.h265_encoder == "nvenc":
            encoder = [
                "-c:v",
                "hevc_nvenc",
                "-rc",
                "vbr",
                "-cq",
                crf,
                "-b:v",
                "0",
                "-preset",
                NVENC_PRESETS[preset],
            ]
        elif self.h265_encoder == "qsv":
            encoder = ["-c:v", "hevc_qsv", "-global_quality", crf, "-preset", QSV_PRESETS.get(preset, "medium")]
        elif self.h265_encoder == "amf":
            quality = AMF_QUALITY.get(preset, "balanced")
            encoder = ["-c:v", "hevc_amf", "-rc", "cqp", "-qp_i", crf, "-qp_p", crf, "-quality", quality]
        else:
            encoder = ["-c:v", "libx265", "-crf", crf, "-preset", preset]
        # hvc1 lets Apple players (QuickTime, Safari) play the file
        return [*encoder, "-tag:v", "hvc1"]

    def encode_h265(self, path: Path) -> bool:
        """Re-encode a downloaded video to H.265 in place, keeping the original if encoding fails."""
        tmp_path = path.with_name(path.name + ".tmp")
        command = self.ffmpeg_prefix() + [
            "-y",
            "-i",
            str(path),
            *self.h265_args(),
            "-c:a",
            "copy",
            "-f",
            "mp4",
            "-metadata",
            FFMPEG_COMMENT,
            str(tmp_path),
        ]
        self.logger.info("      > Encoding to H.265, this might take a minute...")
        self.logger.debug(" ".join(command))
        current_control().emit(Activity(step="encoding"))
        try:
            ret_code = run_logged(command, "FFMPEG")
        except Cancelled:
            tmp_path.unlink(missing_ok=True)
            raise
        if ret_code != 0:
            self.logger.error(f"      > Encoding returned non-zero return code {ret_code}, keeping the original")
            tmp_path.unlink(missing_ok=True)
            return False
        os.replace(tmp_path, path)
        self.logger.info("      > Encoding complete")
        return True

    def mux_process(
        self,
        video_filepath: Path | str,
        audio_filepath: Path | str | None,
        video_title: str,
        output_path: Path | str,
        key: str | None = None,
    ) -> int:
        decryption_arg = ["-decryption_key", key] if key is not None else []
        command = self.ffmpeg_prefix() + ["-y", *decryption_arg, "-i", str(video_filepath)]
        if audio_filepath is not None:
            command += [*decryption_arg, "-i", str(audio_filepath)]
        if self.use_h265:
            command += [*self.h265_args(), "-c:a", "copy"]
        else:
            command += ["-c", "copy"]
        command += [
            "-fflags",
            "+bitexact",
            "-shortest",
            "-map_metadata",
            "-1",
            "-metadata",
            f"title={video_title}",
            "-metadata",
            FFMPEG_COMMENT,
            str(output_path),
        ]

        self.logger.debug(" ".join(command))
        ret_code = run_logged(command, "FFMPEG")
        if ret_code != 0:
            raise Exception("Muxing returned a non-zero exit code")
        return ret_code

    def handle_segments(
        self,
        url: str,
        format_id: str,
        lecture_id: str,
        video_title: str,
        output_path: Path,
        chapter_dir: Path,
        *,
        portal_name: str | None,
        course_id: int | str | None,
    ) -> bool:
        """Download the tracks of a DRM lecture, decrypt and merge them into output_path."""
        video_filepath_enc = chapter_dir / f"{lecture_id}.encrypted.mp4"
        audio_filepath_enc = chapter_dir / f"{lecture_id}.encrypted.m4a"
        temp_output_path = chapter_dir / f"{lecture_id}.mp4"
        succeeded = False

        try:
            self.logger.info("> Downloading Lecture Tracks...")
            args = [
                *self.ytdlp_command(),
                "--enable-file-urls",
                "--force-generic-extractor",
                "--allow-unplayable-formats",
                "--concurrent-fragments",
                f"{self.config.concurrent_downloads}",
                "--downloader",
                "aria2c",
                "--fixup",
                "never",
                "-k",
                "-P",
                os.path.abspath(chapter_dir),
                "-o",
                f"{lecture_id}.encrypted.%(ext)s",
                "-f",
                format_id,
                f"{url}",
            ]
            ret_code = run_logged(args, "YTDLP", label=output_path.name, env=self.ytdlp_env())
            self.logger.info("> Lecture Tracks Downloaded")

            if ret_code != 0:
                self.logger.warning("Return code from the downloader was non-0 (error), skipping!")
                return False

            try:
                pssh = extract_pssh(video_filepath_enc)
            except Exception:
                self.logger.exception("    > Couldn't read the downloaded video track, skipping!")
                return False
            if pssh is None or not pssh.key_ids:
                self.logger.error("No Widevine PSSH found in the video track, skipping!")
                return False
            kid = pssh.key_ids[0]

            self.logger.debug(f"KID is: {kid.hex}")
            self.logger.debug(f"PSSH is: {pssh}")

            key = self.keys.get(kid.hex.replace("-", "")) if kid is not None else None

            if not key and not self.device:
                self.logger.error("No key found and no device is available to make a license request, skipping!")
                return False

            if not key:
                self.logger.debug("Requesting a media license token...")
                try:
                    media_license_token = self.api.get_media_license_token(portal_name, course_id, lecture_id)
                except Exception as e:
                    self.logger.error(f"Failed to get media license token: {e}")
                    return False

                license_url = LICENSE_URL.format(portal_name=portal_name, auth_token=media_license_token)
                session_id = self.cdm.open()
                try:
                    challenge = self.cdm.get_license_challenge(session_id, pssh, "STREAMING", False)
                    self.logger.debug(f"Making license request to {license_url}")
                    r = self.api.session._post(license_url, challenge)
                    self.cdm.parse_license(session_id, r.content)
                    keys = self.cdm.get_keys(session_id, "CONTENT")
                    key = next((k.key.hex() for k in keys if k.kid == kid), None)
                except Exception as e:
                    self.logger.error(f"Failed to get license: {e}")
                finally:
                    self.cdm.close(session_id)

                if not key:
                    self.logger.error("Failed to get decryption key, skipping!")
                    return False

                self.keys[kid.hex.replace("-", "")] = key
                self.save_keys()
                self.logger.debug(f"Got decryption key: {key}")

            # silent lectures only have a video format (#303), otherwise format_id is "<video>,<audio>"
            has_audio = "," in format_id
            if has_audio:
                fixed = fix_empty_saiz(audio_filepath_enc)
                if fixed:
                    self.logger.debug(f"> Removed {fixed} empty saiz/saio boxes from the audio track")
                self.logger.info("> Merging video and audio, this might take a minute...")
            else:
                self.logger.info("> Lecture has no audio track, decrypting video only...")

            self.mux_process(
                video_filepath_enc,
                audio_filepath_enc if has_audio else None,
                video_title,
                temp_output_path,
                key,
            )
            self.logger.debug("> Merging complete, renaming final file...")
            os.replace(temp_output_path, output_path)
            self.logger.debug("> Cleaning up temporary files...")
            succeeded = True
            return True
        except Cancelled:
            raise
        except Exception:
            self.logger.exception("    > Unexpected error while downloading the DRM lecture")
            return False
        finally:
            leftovers = list(chapter_dir.glob(f"{lecture_id}.encrypted.*"))
            if not succeeded:
                leftovers.append(temp_output_path)
            for path in leftovers:
                if path.is_file():
                    try:
                        path.unlink(missing_ok=True)
                    except OSError as error:
                        self.logger.debug(f"    > Couldn't remove {path}: {error}")
            if url.startswith("file://"):
                try:
                    # url2pathname handles both file:///dir/name and Windows' file:///C:/dir/name
                    Path(url2pathname(urlsplit(url).path)).unlink(missing_ok=True)
                except OSError:
                    pass

    def download_lecture(
        self,
        lecture: dict,
        lecture_path: Path,
        chapter_dir: Path,
        *,
        portal_name: str | None,
        course_id: int | str | None,
    ) -> bool:
        lecture_id = lecture.get("id")
        lecture_title = lecture.get("lecture_title")
        is_encrypted = lecture.get("is_encrypted")

        if is_encrypted:
            lecture_sources = lecture.get("video_sources") or []
            if not lecture_sources:
                self.logger.info(f"      > Lecture '{lecture_title}' is missing media links")
                self.logger.debug("Lecture source count: 0")
                return False

            lecture_sources = sorted(lecture_sources, key=lambda x: int(x.get("height") or 0))
            source = lecture_sources[-1]
            if isinstance(self.config.quality, int):
                source = min(lecture_sources, key=lambda x: abs(int(x.get("height") or 0) - self.config.quality))
            self.logger.info(
                f"      > Lecture '{lecture_title}' has DRM, attempting to download. Selected quality: {source.get('height')}"
            )
            return self.handle_segments(
                source.get("download_url"),
                source.get("format_id"),
                str(lecture_id),
                lecture_title,
                lecture_path,
                chapter_dir,
                portal_name=portal_name,
                course_id=course_id,
            )

        sources = sorted(lecture.get("sources") or [], key=lambda x: int(x.get("height") or 0), reverse=True)
        if not sources:
            self.logger.error("      > Missing sources for lecture %s", lecture_title)
            return False

        if is_downloaded(lecture_path):
            self.logger.info(f"      > Lecture '{lecture_title}' is already downloaded, skipping...")
            return True

        self.logger.info("      > Lecture doesn't have DRM, attempting to download...")
        source = sources[0]
        if isinstance(self.config.quality, int):
            source = min(sources, key=lambda x: abs(int(x.get("height") or 0) - self.config.quality))
        try:
            self.logger.info("      ====== Selected quality: %s %s", source.get("type"), source.get("height"))
            url = source.get("download_url")
            if source.get("type") == "hls":
                output_template = str(lecture_path.with_suffix("")).replace("%", "%%") + ".%(ext)s"
                # yt-dlp's own downloader fetches the fragments: through aria2c, the progress would only be known
                # once the lecture is complete
                cmd = [
                    *self.ytdlp_command(),
                    "--ignore-config",
                    "--enable-file-urls",
                    "--force-generic-extractor",
                    "--concurrent-fragments",
                    f"{self.config.concurrent_downloads}",
                    "--socket-timeout",
                    "30",
                    "--retries",
                    "3",
                    "--fragment-retries",
                    "3",
                    "--abort-on-unavailable-fragments",
                    "-o",
                    output_template,
                    f"{url}",
                ]
                ret_code = run_logged(cmd, "YTDLP", label=lecture_path.name)
                if ret_code == 0:
                    self.logger.info("      > HLS Download success")
                    if self.use_h265:
                        self.encode_h265(lecture_path)
                    return True
                self.logger.error(f"      > HLS download failed with return code {ret_code}")
                return False

            aria_kwargs = {"aria2c": self.config.aria2c_path}
            if self.config.max_download_rate:
                aria_kwargs["max_rate"] = self.config.max_download_rate
            ret_code = download_aria(url, chapter_dir, lecture_path.name, **aria_kwargs)
            self.logger.debug(f"      > Download return code: {ret_code}")
            if self.use_h265:
                self.encode_h265(lecture_path)
            return True
        except Cancelled:
            raise
        except Exception:
            self.logger.exception(">        Error downloading lecture")
            return False

    def download_caption(self, caption: dict, video_file_name: str, lecture_dir: Path, tries: int = 0) -> bool:
        name = "{}.{}".format(
            Path(video_file_name).stem, sanitize_filename(str(caption.get("language") or "unknown"))
        )
        ext = caption.get("extension")
        filepath = lecture_dir / f"{name}.{ext}"
        srt_filepath = lecture_dir / f"{name}.srt"
        is_vtt = ext == "vtt"

        if is_downloaded(filepath) or (is_vtt and srt_filepath.is_file()):
            self.logger.info("    > Caption '%s' already downloaded.", filepath.name)
            return True

        self.logger.info("    >  Downloading caption: '%s'", filepath.name)
        try:
            aria_kwargs = {"aria2c": self.config.aria2c_path}
            if self.config.max_download_rate:
                aria_kwargs["max_rate"] = self.config.max_download_rate
            ret_code = download_aria(caption.get("download_url"), lecture_dir, filepath.name, **aria_kwargs)
            self.logger.debug(f"      > Download return code: {ret_code}")
        except Cancelled:
            raise
        except Exception as e:
            if tries >= 3:
                self.logger.error(f"    > Error downloading caption: {e}. Exceeded retries, skipping.")
                current_control().emit(
                    Activity(
                        step="warning", message="Couldn't download captions; continuing with the rest.", level="error"
                    )
                )
                return False
            self.logger.error(f"    > Error downloading caption: {e}. Will retry {3 - tries} more times.")
            current_control().emit(
                Activity(
                    step="warning",
                    message=f"Caption download timed out, retrying ({tries + 1}/3)...",
                    level="warning",
                )
            )
            return self.download_caption(caption, video_file_name, lecture_dir, tries + 1)

        if is_vtt:
            try:
                self.logger.debug("    > Converting caption to SRT format...")
                convert(lecture_dir, name)
                self.logger.debug("    > Caption conversion complete.")
                if not self.config.keep_vtt:
                    filepath.unlink(missing_ok=True)
            except Exception:
                self.logger.exception("    > Error converting caption")
                return False
        return True
