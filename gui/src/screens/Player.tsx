import {
  ArrowSquareOutIcon,
  ArrowsOutSimpleIcon,
  BookmarkSimpleIcon,
  CaretLeftIcon as ChevronLeft,
  CaretRightIcon as ChevronRight,
  CheckCircleIcon as CheckCircle2,
  ClosedCaptioningIcon as Subtitles,
  ClockClockwiseIcon,
  ClockCounterClockwiseIcon,
  CornersInIcon,
  CornersOutIcon,
  DownloadSimpleIcon,
  FileTextIcon,
  FolderOpenIcon as FolderOpen,
  MagnifyingGlassIcon,
  PaperclipIcon,
  PauseIcon,
  PictureInPictureIcon,
  PlayCircleIcon as PlayCircle,
  PlayIcon,
  RepeatIcon,
  SpeakerHighIcon,
  SpeakerLowIcon,
  SpeakerXIcon,
  TrashIcon,
  WarningCircleIcon,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { LibraryCourse, LibraryLecture, LibraryResource, StudyNote, TranscriptCue } from "../bridge/types";
import { Button } from "../components/ui";
import { t } from "../copy";
import { formatSize } from "../format";
import { useApp } from "../state/context";

const SPEEDS = [0.75, 1, 1.25, 1.5, 2];
type SidebarTab = "lectures" | "transcript" | "notes";

function formatClock(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function Player({ course }: { course: LibraryCourse }) {
  const { bridge, state, dispatch } = useApp();
  const flatLectures = useMemo(
    () =>
      course.chapters.flatMap((chapter) =>
        chapter.lectures.map((lecture) => ({
          ...lecture,
          chapterTitle: chapter.title,
          chapterResources: chapter.resources ?? ([] as LibraryResource[]),
        })),
      ),
    [course],
  );

  const initialLecture = useMemo(() => {
    if (state.playerJump) {
      const jumped = flatLectures.find((l) => l.id === state.playerJump?.lectureId);
      if (jumped) return jumped;
    }
    if (course.last_lecture) {
      const found = flatLectures.find((l) => l.id === course.last_lecture);
      if (found) return found;
    }
    const firstUnwatched = flatLectures.find((l) => !course.watched.includes(l.id));
    return firstUnwatched ?? flatLectures[0] ?? null;
  }, [course, flatLectures, state.playerJump]);

  const [activeId, setActiveId] = useState<string | null>(initialLecture?.id ?? null);
  const [mediaUrl, setMediaUrl] = useState<string | null>(null);
  const [codecError, setCodecError] = useState(false);
  const [captionLang, setCaptionLang] = useState<string>("off");
  const [captionUrl, setCaptionUrl] = useState<string | null>(null);
  const [cues, setCues] = useState<TranscriptCue[]>([]);
  const [transcriptQuery, setTranscriptQuery] = useState("");
  const [currentTime, setCurrentTime] = useState(0);
  const [speed, setSpeed] = useState<number>(state.settings?.player_speed ?? 1);
  const [autoplay, setAutoplay] = useState<boolean>(state.settings?.player_autoplay ?? true);
  const [shouldAutoPlayNext, setShouldAutoPlayNext] = useState(false);
  const [upNextSeconds, setUpNextSeconds] = useState<number | null>(null);
  const [theatre, setTheatre] = useState(false);
  const [loopA, setLoopA] = useState<number | null>(null);
  const [loopB, setLoopB] = useState<number | null>(null);
  const [sidebarTab, setSidebarTab] = useState<SidebarTab>("lectures");
  const [notesByLecture, setNotesByLecture] = useState<Record<string, StudyNote[]>>({});
  const [noteDraft, setNoteDraft] = useState("");
  const [notesExported, setNotesExported] = useState(false);
  const [watched, setWatched] = useState<Set<string>>(() => new Set(course.watched));
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const noteInputRef = useRef<HTMLInputElement | null>(null);
  const lastSavedAt = useRef<number>(0);
  const pendingSeek = useRef<number | null>(state.playerJump?.timestamp ?? null);

  const activeIndex = flatLectures.findIndex((l) => l.id === activeId);
  const activeLecture: (LibraryLecture & { chapterTitle: string; chapterResources: LibraryResource[] }) | null =
    activeIndex >= 0 ? flatLectures[activeIndex] : null;
  const isArticle = activeLecture?.kind === "article";

  // React to explicit jump requests (e.g. from cross-library transcript search)
  useEffect(() => {
    if (!state.playerJump) return;
    pendingSeek.current = state.playerJump.timestamp;
    setActiveId(state.playerJump.lectureId);
    setShouldAutoPlayNext(true);
  }, [state.playerJump?.nonce]);

  // Load saved study notes for this course
  useEffect(() => {
    if (!bridge.get_notes) return;
    let current = true;
    void bridge.get_notes(course.id).then((notes) => {
      if (current) setNotesByLecture(notes);
    });
    return () => {
      current = false;
    };
  }, [bridge, course.id]);

  // Resolve local HTTP Range media URL whenever the active lecture changes
  useEffect(() => {
    if (!activeLecture || !bridge.get_media_url) return;
    let current = true;
    setMediaUrl(null);
    setCodecError(false);
    setUpNextSeconds(null);
    setLoopA(null);
    setLoopB(null);
    setCurrentTime(0);
    setDuration(0);
    setPlaying(false);
    void bridge.get_media_url(activeLecture.path).then((res) => {
      if (current && res.ok) setMediaUrl(res.url);
    });
    if (activeLecture.captions.length > 0) {
      setCaptionLang(activeLecture.captions[0].lang);
    } else {
      setCaptionLang("off");
    }
    return () => {
      current = false;
    };
  }, [activeLecture?.id, bridge]);

  // Resolve caption URL & parsed transcript cues
  useEffect(() => {
    if (!activeLecture || captionLang === "off" || !bridge.get_media_url) {
      setCaptionUrl(null);
      setCues([]);
      return;
    }
    const track = activeLecture.captions.find((c) => c.lang === captionLang);
    if (!track) {
      setCaptionUrl(null);
      setCues([]);
      return;
    }
    let current = true;
    void bridge.get_media_url(track.path).then((res) => {
      if (current && res.ok) setCaptionUrl(res.url);
    });
    void bridge.get_transcript?.(track.path).then((res) => {
      if (current && res?.ok) setCues(res.cues);
    });
    return () => {
      current = false;
    };
  }, [activeLecture?.id, captionLang, bridge]);

  // Apply playback speed to video element
  useEffect(() => {
    if (videoRef.current) videoRef.current.playbackRate = speed;
  }, [speed, mediaUrl]);

  // Up-next countdown timer
  useEffect(() => {
    if (upNextSeconds === null) return;
    if (upNextSeconds <= 0) {
      setUpNextSeconds(null);
      if (activeIndex + 1 < flatLectures.length) {
        setShouldAutoPlayNext(true);
        setActiveId(flatLectures[activeIndex + 1].id);
      }
      return;
    }
    const timer = setTimeout(() => setUpNextSeconds((s) => (s != null ? s - 1 : null)), 1000);
    return () => clearTimeout(timer);
  }, [upNextSeconds, activeIndex, flatLectures]);

  function changeSpeed(rate: number) {
    setSpeed(rate);
    void bridge.save_settings({ player_speed: rate }).then((saved) => {
      dispatch({ type: "settings", settings: saved.settings });
    });
  }

  function toggleAutoplay() {
    const next = !autoplay;
    setAutoplay(next);
    if (!next) setUpNextSeconds(null);
    void bridge.save_settings({ player_autoplay: next }).then((saved) => {
      dispatch({ type: "settings", settings: saved.settings });
    });
  }

  function cycleLoop() {
    const pos = videoRef.current?.currentTime ?? currentTime;
    if (loopA === null) {
      setLoopA(pos);
      setLoopB(null);
    } else if (loopB === null) {
      if (pos > loopA + 1) setLoopB(pos);
      else setLoopA(null);
    } else {
      setLoopA(null);
      setLoopB(null);
    }
  }

  function seekTo(seconds: number) {
    const el = videoRef.current;
    if (!el) return;
    el.currentTime = Math.max(0, seconds);
    setCurrentTime(el.currentTime);
    if (el.paused) void el.play().catch(() => undefined);
  }

  function togglePlay() {
    const el = videoRef.current;
    if (!el) return;
    if (el.paused) void el.play().catch(() => undefined);
    else el.pause();
  }

  function skip(seconds: number) {
    const el = videoRef.current;
    if (!el) return;
    const end = Number.isFinite(el.duration) ? el.duration : el.currentTime + seconds;
    el.currentTime = Math.min(end, Math.max(0, el.currentTime + seconds));
    setCurrentTime(el.currentTime);
  }

  function changeVolume(value: number) {
    const el = videoRef.current;
    if (!el) return;
    el.volume = value;
    el.muted = value === 0;
  }

  function toggleMute() {
    const el = videoRef.current;
    if (!el) return;
    if (el.muted || el.volume === 0) {
      el.muted = false;
      if (el.volume === 0) el.volume = 0.6;
    } else el.muted = true;
  }

  function toggleFullscreen() {
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    else void stageRef.current?.requestFullscreen?.().catch(() => undefined);
  }

  // The stage (video and its control bar) goes full screen together, so the controls stay on screen
  useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement === stageRef.current);
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);

  // Sync updated watched set back into library state
  function syncLibraryProgress(nextWatched: Set<string>, lectureId: string, pos: number, dur: number) {
    const updated = state.library.map((item) =>
      item.id === course.id
        ? {
            ...item,
            watched: [...nextWatched],
            watched_count: nextWatched.size,
            last_lecture: lectureId,
            last_watched_at: Date.now(),
            positions: { ...item.positions, [lectureId]: { position: pos, duration: dur } },
          }
        : item,
    );
    dispatch({ type: "library", library: updated });
  }

  async function persistProgress(force = false, explicitWatched: boolean | null = null) {
    if (!activeLecture || !bridge.save_watch_progress) return;
    const now = Date.now();
    if (!force && now - lastSavedAt.current < 5000) return;
    lastSavedAt.current = now;
    const el = videoRef.current;
    const pos = el?.currentTime ?? 0;
    const dur = el?.duration && Number.isFinite(el.duration) ? el.duration : 0;
    const res = await bridge.save_watch_progress(course.id, activeLecture.id, pos, dur, explicitWatched);
    if (res.ok) {
      const nextSet = new Set(res.progress.watched);
      setWatched(nextSet);
      syncLibraryProgress(nextSet, activeLecture.id, pos, dur);
    }
  }

  function goTo(index: number, autoStart = false) {
    if (index < 0 || index >= flatLectures.length) return;
    void persistProgress(true);
    setUpNextSeconds(null);
    setShouldAutoPlayNext(autoStart);
    setActiveId(flatLectures[index].id);
  }

  async function submitNote() {
    if (!activeLecture || !noteDraft.trim() || !bridge.add_note) return;
    const ts = videoRef.current?.currentTime ?? currentTime;
    const res = await bridge.add_note(course.id, activeLecture.id, ts, noteDraft);
    if (res.ok) {
      setNotesByLecture(res.notes);
      setNoteDraft("");
    }
  }

  async function removeNote(noteId: string) {
    if (!activeLecture || !bridge.delete_note) return;
    const res = await bridge.delete_note(course.id, activeLecture.id, noteId);
    if (res.ok) setNotesByLecture(res.notes);
  }

  async function exportAllNotes() {
    if (!bridge.export_notes) return;
    const res = await bridge.export_notes(course.id, course.title);
    if (res.ok) {
      setNotesExported(true);
      setTimeout(() => setNotesExported(false), 2000);
    }
  }

  async function togglePiP() {
    const el = videoRef.current;
    if (!el || typeof document.pictureInPictureEnabled === "undefined") return;
    try {
      if (document.pictureInPictureElement) await document.exitPictureInPicture();
      else await el.requestPictureInPicture?.();
    } catch {
      // ignore unsupported PiP in embedded webviews
    }
  }

  // Keyboard shortcuts
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const tag = (event.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (event.key.toLowerCase() === "b") {
        event.preventDefault();
        setTheatre(false);
        setSidebarTab("notes");
        videoRef.current?.pause();
        requestAnimationFrame(() => noteInputRef.current?.focus());
        return;
      }
      const el = videoRef.current;
      if (!el) return;
      if (event.key === " ") {
        // a focused button handles Space itself; anywhere else Space plays and pauses
        if (tag === "BUTTON") return;
        event.preventDefault();
        if (el.paused) void el.play();
        else el.pause();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        el.currentTime = Math.max(0, el.currentTime - 5);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        el.currentTime = Math.min(el.duration || el.currentTime + 5, el.currentTime + 5);
      } else if (event.key.toLowerCase() === "j") {
        el.currentTime = Math.max(0, el.currentTime - 10);
      } else if (event.key.toLowerCase() === "l") {
        el.currentTime = Math.min(el.duration || el.currentTime + 10, el.currentTime + 10);
      } else if (event.key.toLowerCase() === "f") {
        toggleFullscreen();
      } else if (event.key.toLowerCase() === "m") {
        toggleMute();
      } else if (event.key.toLowerCase() === "n") {
        goTo(activeIndex + 1, true);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeIndex, flatLectures.length]);

  const isWatched = activeLecture ? watched.has(activeLecture.id) : false;
  const activeNotes = activeLecture ? (notesByLecture[activeLecture.id] ?? []) : [];
  const filteredCues = useMemo(() => {
    const q = transcriptQuery.trim().toLowerCase();
    if (!q) return cues;
    return cues.filter((c) => c.text.toLowerCase().includes(q));
  }, [cues, transcriptQuery]);

  const loopLabel =
    loopA === null ? t("player.loop_set_a") : loopB === null ? t("player.loop_set_b") : t("player.loop_clear");

  return (
    <main aria-label={course.title} className="flex min-h-0 flex-1 flex-col overflow-hidden">
      {/* Top player header */}
      <header className="flex shrink-0 items-center justify-between gap-4 border-b border-divider px-6 py-3.5">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={() => {
              void persistProgress(true);
              dispatch({ type: "open_player", courseId: null });
            }}
            className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-control px-2 py-1 text-caption font-medium text-muted transition-colors hover:bg-surface hover:text-text"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            {t("player.back")}
          </button>
          <span className="h-4 w-px bg-divider" aria-hidden="true" />
          <h1 className="truncate text-[15px] font-semibold text-text">{course.title}</h1>
        </div>
        <div className="flex shrink-0 items-center gap-2.5">
          <span className="hidden font-mono text-[12px] text-muted tabular-nums sm:inline">
            {t("library.watched_progress", { watched: watched.size, total: course.lecture_count })}
          </span>
          <Button variant="secondary" onClick={() => setTheatre((v) => !v)}>
            <ArrowsOutSimpleIcon size={15} aria-hidden />
            {t("player.theatre")}
          </Button>
          <Button variant="secondary" onClick={() => void bridge.open_folder(course.folder)}>
            <FolderOpen className="h-4 w-4" aria-hidden="true" />
            {t("done.open_folder")}
          </Button>
        </div>
      </header>

      {/* Main split: video/article stage + 3-tab studio sidebar */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
        {/* Video & controls column */}
        <div className="scroll-region flex min-w-0 flex-1 flex-col gap-4 overflow-y-auto p-5">
          <div
            ref={stageRef}
            className={`relative flex shrink-0 flex-col overflow-hidden bg-zinc-950 ${
              fullscreen ? "h-full w-full" : "rounded-panel border border-divider"
            }`}
          >
            {isArticle ? (
              mediaUrl ? (
                <iframe
                  key={mediaUrl}
                  src={mediaUrl}
                  title={activeLecture?.title ?? "Article"}
                  sandbox="allow-same-origin"
                  className="aspect-video min-h-[420px] w-full bg-white"
                />
              ) : (
                <div className="flex aspect-video w-full items-center justify-center text-caption text-zinc-400">
                  Loading article...
                </div>
              )
            ) : codecError ? (
              <div className="flex aspect-video w-full flex-col items-center justify-center gap-4 bg-surface p-8 text-center">
                <WarningCircleIcon size={36} className="text-warning" aria-hidden />
                <p className="max-w-[440px] text-caption text-text">{t("player.codec_error")}</p>
                {activeLecture && bridge.open_file && (
                  <Button
                    variant="primary"
                    icon={ArrowSquareOutIcon}
                    onClick={() => void bridge.open_file?.(activeLecture.path)}
                  >
                    {t("player.open_external")}
                  </Button>
                )}
              </div>
            ) : mediaUrl ? (
              <>
                <video
                  ref={videoRef}
                  key={mediaUrl}
                  src={mediaUrl}
                  playsInline
                  crossOrigin="anonymous"
                  onClick={togglePlay}
                  onDoubleClick={toggleFullscreen}
                  className={`block w-full cursor-pointer bg-zinc-950 object-contain ${
                    fullscreen ? "min-h-0 flex-1" : "aspect-video max-h-[calc(100dvh-230px)]"
                  }`}
                  onError={() => setCodecError(true)}
                  onPlay={() => setPlaying(true)}
                  onPause={() => {
                    setPlaying(false);
                    void persistProgress(true);
                  }}
                  onDurationChange={(e) => {
                    const d = e.currentTarget.duration;
                    setDuration(Number.isFinite(d) ? d : 0);
                  }}
                  onVolumeChange={(e) => {
                    setVolume(e.currentTarget.volume);
                    setMuted(e.currentTarget.muted);
                  }}
                  onLoadedMetadata={(e) => {
                    const el = e.currentTarget;
                    el.playbackRate = speed;
                    setDuration(Number.isFinite(el.duration) ? el.duration : 0);
                    if (pendingSeek.current != null && pendingSeek.current > 0) {
                      el.currentTime = Math.min(el.duration || pendingSeek.current, pendingSeek.current);
                      pendingSeek.current = null;
                    } else {
                      const savedPos = activeLecture ? course.positions[activeLecture.id]?.position : 0;
                      if (savedPos && savedPos > 2 && el.duration && savedPos < el.duration - 5) {
                        el.currentTime = savedPos;
                      }
                    }
                    if (shouldAutoPlayNext) {
                      setShouldAutoPlayNext(false);
                      void el.play().catch(() => undefined);
                    }
                  }}
                  onTimeUpdate={(e) => {
                    const el = e.currentTarget;
                    setCurrentTime(el.currentTime);
                    if (loopA !== null && loopB !== null && el.currentTime >= loopB) {
                      el.currentTime = loopA;
                    }
                    void persistProgress(false);
                  }}
                  onEnded={() => {
                    setPlaying(false);
                    void persistProgress(true, true);
                    if (autoplay && activeIndex + 1 < flatLectures.length) {
                      setUpNextSeconds(5);
                    }
                  }}
                >
                  {captionUrl && (
                    <track
                      key={captionUrl}
                      kind="subtitles"
                      src={captionUrl}
                      srcLang={captionLang}
                      label={captionLang.toUpperCase()}
                      default
                    />
                  )}
                </video>
                <ControlBar
                  playing={playing}
                  currentTime={currentTime}
                  duration={duration}
                  volume={muted ? 0 : volume}
                  fullscreen={fullscreen}
                  captions={
                    activeLecture && activeLecture.captions.length > 0
                      ? {
                          on: captionLang !== "off",
                          toggle: () =>
                            setCaptionLang((lang) => (lang === "off" ? activeLecture.captions[0].lang : "off")),
                        }
                      : null
                  }
                  onTogglePlay={togglePlay}
                  onSkip={skip}
                  onSeek={(seconds) => {
                    const el = videoRef.current;
                    if (!el) return;
                    el.currentTime = seconds;
                    setCurrentTime(seconds);
                  }}
                  onVolume={changeVolume}
                  onToggleMute={toggleMute}
                  onPip={() => void togglePiP()}
                  onToggleFullscreen={toggleFullscreen}
                />
              </>
            ) : (
              <div className="flex aspect-video w-full items-center justify-center text-caption text-zinc-400">
                {t("player.loading")}
              </div>
            )}

            {/* Up-next overlay */}
            {upNextSeconds !== null && activeIndex + 1 < flatLectures.length && (
              <div className="absolute right-4 bottom-20 z-10 flex items-center gap-3 rounded-panel border border-divider bg-surface/95 px-4 py-3 shadow-lg backdrop-blur-sm">
                <div className="min-w-0">
                  <p className="text-[12px] font-semibold text-accent-text">
                    {t("player.up_next", { seconds: upNextSeconds })}
                  </p>
                  <p className="max-w-[220px] truncate text-[13px] font-medium text-text">
                    {flatLectures[activeIndex + 1].title}
                  </p>
                </div>
                <Button variant="primary" onClick={() => goTo(activeIndex + 1, true)}>
                  {t("player.play_now")}
                </Button>
                <Button variant="secondary" onClick={() => setUpNextSeconds(null)}>
                  {t("download.cancel")}
                </Button>
              </div>
            )}
          </div>

          {/* Lecture title & controls bar */}
          {activeLecture && (
            <div className="flex flex-col gap-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-[12px] font-medium text-muted">{activeLecture.chapterTitle}</p>
                  <h2 className="text-[18px] font-semibold text-text">{activeLecture.title}</h2>
                </div>
                <div className="flex items-center gap-2">
                  <Button variant="secondary" disabled={activeIndex <= 0} onClick={() => goTo(activeIndex - 1)}>
                    <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                    {t("player.previous")}
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={activeIndex >= flatLectures.length - 1}
                    onClick={() => goTo(activeIndex + 1)}
                  >
                    {t("player.next")}
                    <ChevronRight className="h-4 w-4" aria-hidden="true" />
                  </Button>
                </div>
              </div>

              <div className="card-panel flex flex-wrap items-center justify-between gap-3 px-4 py-2.5">
                {/* Speed pills */}
                {!isArticle ? (
                  <div className="flex flex-wrap items-center gap-1">
                    {SPEEDS.map((rate) => (
                      <button
                        key={rate}
                        type="button"
                        onClick={() => changeSpeed(rate)}
                        className={`h-7 cursor-pointer rounded-control px-2.5 font-mono text-[12px] font-medium transition-colors ${
                          speed === rate ? "bg-accent text-on-accent" : "text-muted hover:bg-bg hover:text-text"
                        }`}
                      >
                        {rate}x
                      </button>
                    ))}
                  </div>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-caption text-muted">
                    <FileTextIcon size={16} aria-hidden />
                    HTML
                  </span>
                )}

                <div className="flex flex-wrap items-center gap-2">
                  {/* Captions selector */}
                  {!isArticle && activeLecture.captions.length > 0 && (
                    <label className="flex items-center gap-1.5 text-caption text-muted">
                      <Subtitles className="h-4 w-4" aria-hidden="true" />
                      <select
                        aria-label={t("course.captions_language")}
                        value={captionLang}
                        onChange={(e) => setCaptionLang(e.target.value)}
                        className="h-8 rounded-control border border-divider bg-bg px-2 text-[13px] text-text"
                      >
                        <option value="off">{t("player.captions_off")}</option>
                        {activeLecture.captions.map((cap) => (
                          <option key={cap.lang} value={cap.lang}>
                            {cap.label}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}

                  {!isArticle && (
                    <>
                      <button
                        type="button"
                        onClick={toggleAutoplay}
                        className={`inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-control px-2.5 text-[12.5px] font-medium transition-colors ${
                          autoplay
                            ? "bg-accent-soft text-accent-text"
                            : "border border-divider bg-bg text-muted hover:text-text"
                        }`}
                      >
                        {t("player.autoplay")}
                      </button>
                      <button
                        type="button"
                        onClick={cycleLoop}
                        className={`inline-flex h-8 cursor-pointer items-center gap-1 rounded-control px-2.5 text-[12.5px] font-medium transition-colors ${
                          loopA !== null
                            ? "bg-accent-soft text-accent-text"
                            : "border border-divider bg-bg text-muted hover:text-text"
                        }`}
                      >
                        <RepeatIcon size={14} aria-hidden />
                        {loopLabel}
                      </button>
                    </>
                  )}

                  {bridge.open_file && (
                    <button
                      type="button"
                      onClick={() => void bridge.open_file?.(activeLecture.path)}
                      className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-control border border-divider bg-bg px-2.5 text-[12.5px] font-medium text-muted hover:border-line-hover hover:text-text"
                    >
                      <ArrowSquareOutIcon size={14} aria-hidden />
                      {t("player.open_external")}
                    </button>
                  )}

                  {/* Mark watched toggle */}
                  <button
                    type="button"
                    onClick={() => void persistProgress(true, !isWatched)}
                    className={`inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-control px-3 text-[13px] font-medium transition-colors ${
                      isWatched
                        ? "bg-accent-soft text-accent-text"
                        : "border border-divider bg-bg text-text hover:border-line-hover"
                    }`}
                  >
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                    {isWatched ? t("player.watched") : t("player.mark_watched")}
                  </button>
                </div>
              </div>

              {/* Chapter downloadable resources */}
              {activeLecture.chapterResources.length > 0 && (
                <section className="card-panel flex flex-col gap-2 p-4">
                  <h3 className="flex items-center gap-1.5 text-[13px] font-semibold text-heading">
                    <PaperclipIcon size={15} aria-hidden />
                    {t("player.resources")} ({activeLecture.chapterResources.length})
                  </h3>
                  <ul className="flex flex-wrap gap-2">
                    {activeLecture.chapterResources.map((res) => (
                      <li key={res.path}>
                        <button
                          type="button"
                          onClick={() => void bridge.open_file?.(res.path)}
                          className="inline-flex cursor-pointer items-center gap-2 rounded-control border border-divider bg-bg px-3 py-1.5 text-[12.5px] text-text transition-colors hover:border-accent hover:text-accent-text"
                        >
                          <span className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] font-semibold text-muted">
                            {res.ext}
                          </span>
                          <span className="max-w-[240px] truncate">{res.name}</span>
                          <span className="font-mono text-[11px] text-muted tabular-nums">
                            {formatSize(res.size_bytes)}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              <p className="text-[12px] text-muted">{t("player.shortcuts")}</p>
            </div>
          )}
        </div>

        {/* Right studio sidebar: Lectures | Transcript | Notes */}
        {!theatre && (
          <aside
            aria-label={t("player.lectures")}
            className="flex w-full shrink-0 flex-col border-t border-divider bg-surface/50 lg:w-[300px] lg:border-t-0 lg:border-l xl:w-[340px]"
          >
            {/* Studio tabs */}
            <div className="flex shrink-0 items-center gap-1 border-b border-divider px-3 py-2.5">
              {(
                [
                  ["lectures", t("player.tab_lectures")],
                  ["transcript", t("player.tab_transcript")],
                  ["notes", t("player.tab_notes")],
                ] as [SidebarTab, string][]
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setSidebarTab(id)}
                  className={`h-8 flex-1 cursor-pointer rounded-control px-2 text-[13px] font-medium transition-colors ${
                    sidebarTab === id ? "bg-bg text-text shadow-xs ring-1 ring-divider" : "text-muted hover:text-text"
                  }`}
                >
                  {label}
                  {id === "notes" && activeNotes.length > 0 ? ` (${activeNotes.length})` : ""}
                </button>
              ))}
            </div>

            {/* Tab 1: Lectures */}
            {sidebarTab === "lectures" && (
              <div className="scroll-region flex-1 overflow-y-auto divide-y divide-divider">
                {course.chapters.map((chapter) => (
                  <div key={chapter.index} className="flex flex-col">
                    <div className="bg-surface/80 px-4 py-2 text-[12px] font-semibold text-muted">
                      {chapter.index}. {chapter.title}
                    </div>
                    <ul className="flex flex-col">
                      {chapter.lectures.map((lecture) => {
                        const isCurrent = lecture.id === activeId;
                        const done = watched.has(lecture.id);
                        return (
                          <li key={lecture.id}>
                            <button
                              type="button"
                              onClick={() => {
                                void persistProgress(true);
                                setShouldAutoPlayNext(false);
                                setActiveId(lecture.id);
                              }}
                              className={`flex w-full cursor-pointer items-start gap-2.5 px-4 py-2.5 text-left text-[13px] transition-colors ${
                                isCurrent ? "bg-accent-soft font-medium text-accent-text" : "text-text hover:bg-bg/70"
                              }`}
                            >
                              {done ? (
                                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-accent-text" aria-hidden="true" />
                              ) : lecture.kind === "article" ? (
                                <FileTextIcon
                                  className={`mt-0.5 h-4 w-4 shrink-0 ${isCurrent ? "text-accent-text" : "text-muted"}`}
                                  aria-hidden="true"
                                />
                              ) : (
                                <PlayCircle
                                  className={`mt-0.5 h-4 w-4 shrink-0 ${isCurrent ? "text-accent-text" : "text-muted"}`}
                                  aria-hidden="true"
                                />
                              )}
                              <span className="min-w-0 flex-1 leading-snug">{lecture.title}</span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ))}
              </div>
            )}

            {/* Tab 2: Interactive Transcript */}
            {sidebarTab === "transcript" && (
              <div className="flex min-h-0 flex-1 flex-col">
                {cues.length > 0 && (
                  <div className="border-b border-divider p-3">
                    <div className="relative">
                      <MagnifyingGlassIcon
                        size={15}
                        aria-hidden
                        className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-muted"
                      />
                      <input
                        type="search"
                        value={transcriptQuery}
                        onChange={(e) => setTranscriptQuery(e.target.value)}
                        placeholder={t("player.transcript_search")}
                        aria-label={t("player.transcript_search")}
                        className="h-8 w-full rounded-control border border-divider bg-bg pr-2.5 pl-8 text-[13px] text-text focus:border-accent"
                      />
                    </div>
                  </div>
                )}
                <div className="scroll-region flex-1 overflow-y-auto p-2">
                  {filteredCues.length === 0 ? (
                    <p className="px-4 py-10 text-center text-caption text-muted">{t("player.transcript_empty")}</p>
                  ) : (
                    <ul className="flex flex-col gap-0.5">
                      {filteredCues.map((cue, idx) => {
                        const isActiveCue = currentTime >= cue.start && currentTime <= cue.end + 0.25;
                        return (
                          <li key={`${cue.start}-${idx}`}>
                            <button
                              type="button"
                              onClick={() => seekTo(cue.start)}
                              className={`flex w-full cursor-pointer items-start gap-2.5 rounded-control px-2.5 py-2 text-left text-[13px] transition-colors ${
                                isActiveCue ? "bg-accent-soft text-accent-text" : "text-text hover:bg-bg/80"
                              }`}
                            >
                              <span className="mt-0.5 shrink-0 font-mono text-[11px] text-muted tabular-nums">
                                {formatClock(cue.start)}
                              </span>
                              <span className="min-w-0 flex-1 leading-relaxed">{cue.text}</span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              </div>
            )}

            {/* Tab 3: Timestamped Study Notes */}
            {sidebarTab === "notes" && (
              <div className="flex min-h-0 flex-1 flex-col">
                <div className="flex flex-col gap-2 border-b border-divider p-3">
                  <div className="flex items-center gap-2">
                    <input
                      ref={noteInputRef}
                      type="text"
                      value={noteDraft}
                      onChange={(e) => setNoteDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          void submitNote();
                        }
                      }}
                      placeholder={t("player.notes_placeholder")}
                      aria-label={t("player.notes_placeholder")}
                      className="h-9 min-w-0 flex-1 rounded-control border border-divider bg-bg px-3 text-[13px] text-text focus:border-accent"
                    />
                    <Button variant="primary" disabled={!noteDraft.trim()} onClick={() => void submitNote()}>
                      {t("player.notes_save")}
                    </Button>
                  </div>
                  <div className="flex items-center justify-between text-[12px] text-muted">
                    <span className="inline-flex items-center gap-1 font-mono tabular-nums">
                      <BookmarkSimpleIcon size={13} aria-hidden />
                      {formatClock(currentTime)}
                    </span>
                    <button
                      type="button"
                      onClick={() => void exportAllNotes()}
                      className="inline-flex cursor-pointer items-center gap-1 font-medium text-accent-text hover:underline"
                    >
                      <DownloadSimpleIcon size={13} aria-hidden />
                      {notesExported ? t("done.copied") : t("player.notes_export")}
                    </button>
                  </div>
                </div>

                <div className="scroll-region flex-1 overflow-y-auto p-3">
                  {activeNotes.length === 0 ? (
                    <p className="px-3 py-8 text-center text-caption text-muted">{t("player.notes_empty")}</p>
                  ) : (
                    <ul className="flex flex-col gap-2">
                      {activeNotes.map((note) => (
                        <li
                          key={note.id}
                          className="card-panel flex items-start justify-between gap-2 p-2.5 text-[13px]"
                        >
                          <div className="min-w-0 flex-1">
                            <button
                              type="button"
                              onClick={() => seekTo(note.timestamp)}
                              className="mb-1 inline-flex cursor-pointer rounded-full bg-accent-soft px-2 py-0.5 font-mono text-[11px] font-medium text-accent-text tabular-nums hover:underline"
                            >
                              {formatClock(note.timestamp)}
                            </button>
                            <p className="break-words text-text">{note.text}</p>
                          </div>
                          <button
                            type="button"
                            onClick={() => void removeNote(note.id)}
                            aria-label={t("dash.remove")}
                            className="flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-control text-muted hover:text-danger"
                          >
                            <TrashIcon size={14} aria-hidden />
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </aside>
        )}
      </div>
    </main>
  );
}

/** The video's own controls: always shown below the picture, never clipped or faded out. */
function ControlBar({
  playing,
  currentTime,
  duration,
  volume,
  fullscreen,
  captions,
  onTogglePlay,
  onSkip,
  onSeek,
  onVolume,
  onToggleMute,
  onPip,
  onToggleFullscreen,
}: {
  playing: boolean;
  currentTime: number;
  duration: number;
  volume: number;
  fullscreen: boolean;
  captions: { on: boolean; toggle: () => void } | null;
  onTogglePlay: () => void;
  onSkip: (seconds: number) => void;
  onSeek: (seconds: number) => void;
  onVolume: (value: number) => void;
  onToggleMute: () => void;
  onPip: () => void;
  onToggleFullscreen: () => void;
}) {
  const progress = duration > 0 ? Math.min(100, (currentTime / duration) * 100) : 0;
  const VolumeIcon = volume === 0 ? SpeakerXIcon : volume < 0.5 ? SpeakerLowIcon : SpeakerHighIcon;
  const pipSupported = typeof document !== "undefined" && Boolean(document.pictureInPictureEnabled);
  return (
    <div className="flex shrink-0 flex-col gap-1.5 bg-zinc-900 px-3 pt-2.5 pb-2 text-zinc-100">
      <input
        type="range"
        min={0}
        max={duration || 0}
        step={0.1}
        value={Math.min(currentTime, duration || 0)}
        disabled={!duration}
        aria-label={t("player.seek")}
        aria-valuetext={`${formatClock(currentTime)} / ${formatClock(duration)}`}
        onChange={(e) => onSeek(Number(e.target.value))}
        className="player-range w-full"
        style={{ "--fill": `${progress}%` } as React.CSSProperties}
      />
      <div className="flex items-center gap-1">
        <IconButton label={playing ? t("player.pause") : t("player.play")} onClick={onTogglePlay}>
          {playing ? <PauseIcon size={18} weight="fill" /> : <PlayIcon size={18} weight="fill" />}
        </IconButton>
        <IconButton label={t("player.back_10")} onClick={() => onSkip(-10)}>
          <ClockCounterClockwiseIcon size={18} />
        </IconButton>
        <IconButton label={t("player.forward_10")} onClick={() => onSkip(10)}>
          <ClockClockwiseIcon size={18} />
        </IconButton>
        <span className="ml-1.5 font-mono text-[12px] whitespace-nowrap text-zinc-300 tabular-nums">
          {formatClock(currentTime)}
          <span className="text-zinc-500"> / {formatClock(duration)}</span>
        </span>
        <span className="flex-1" />
        <div className="group flex items-center">
          <IconButton label={volume === 0 ? t("player.unmute") : t("player.mute")} onClick={onToggleMute}>
            <VolumeIcon size={18} />
          </IconButton>
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={volume}
            aria-label={t("player.volume")}
            onChange={(e) => onVolume(Number(e.target.value))}
            className="player-range mr-1 w-16"
            style={{ "--fill": `${volume * 100}%` } as React.CSSProperties}
          />
        </div>
        {captions && (
          <IconButton label={t("player.captions")} pressed={captions.on} onClick={captions.toggle}>
            <Subtitles size={18} weight={captions.on ? "fill" : "regular"} />
          </IconButton>
        )}
        {pipSupported && (
          <IconButton label={t("player.pip")} onClick={onPip}>
            <PictureInPictureIcon size={18} />
          </IconButton>
        )}
        <IconButton
          label={fullscreen ? t("player.exit_fullscreen") : t("player.fullscreen")}
          onClick={onToggleFullscreen}
        >
          {fullscreen ? <CornersInIcon size={18} /> : <CornersOutIcon size={18} />}
        </IconButton>
      </div>
    </div>
  );
}

function IconButton({
  label,
  onClick,
  pressed,
  children,
}: {
  label: string;
  onClick: () => void;
  pressed?: boolean;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={pressed}
      onClick={onClick}
      className={`grid size-9 shrink-0 cursor-pointer place-items-center rounded-control transition-colors duration-150 ease-token hover:bg-white/10 active:scale-95 ${
        pressed ? "text-emerald-400" : "text-zinc-100"
      }`}
    >
      {children}
    </button>
  );
}
