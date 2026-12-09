import {
  CaretLeftIcon as ChevronLeft,
  CaretRightIcon as ChevronRight,
  CheckCircleIcon as CheckCircle2,
  ClosedCaptioningIcon as Subtitles,
  FolderOpenIcon as FolderOpen,
  PlayCircleIcon as PlayCircle,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { LibraryCourse, LibraryLecture } from "../bridge/types";
import { Button } from "../components/ui";
import { t } from "../copy";
import { useApp } from "../state/context";

const SPEEDS = [0.75, 1, 1.25, 1.5, 2];

export function Player({ course }: { course: LibraryCourse }) {
  const { bridge, state, dispatch } = useApp();
  const flatLectures = useMemo(
    () =>
      course.chapters.flatMap((chapter) =>
        chapter.lectures.map((lecture) => ({ ...lecture, chapterTitle: chapter.title })),
      ),
    [course],
  );

  const initialLecture = useMemo(() => {
    if (course.last_lecture) {
      const found = flatLectures.find((l) => l.id === course.last_lecture);
      if (found) return found;
    }
    const firstUnwatched = flatLectures.find((l) => !course.watched.includes(l.id));
    return firstUnwatched ?? flatLectures[0] ?? null;
  }, [course, flatLectures]);

  const [activeId, setActiveId] = useState<string | null>(initialLecture?.id ?? null);
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [captionLang, setCaptionLang] = useState<string>("off");
  const [captionUrl, setCaptionUrl] = useState<string | null>(null);
  const [speed, setSpeed] = useState<number>(1);
  const [watched, setWatched] = useState<Set<string>>(() => new Set(course.watched));
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const lastSavedAt = useRef<number>(0);

  const activeIndex = flatLectures.findIndex((l) => l.id === activeId);
  const activeLecture: (LibraryLecture & { chapterTitle: string }) | null =
    activeIndex >= 0 ? flatLectures[activeIndex] : null;

  // Resolve local HTTP Range media URL whenever the active lecture changes
  useEffect(() => {
    if (!activeLecture || !bridge.get_media_url) return;
    let current = true;
    setVideoUrl(null);
    void bridge.get_media_url(activeLecture.path).then((res) => {
      if (current && res.ok) setVideoUrl(res.url);
    });
    // Default to first caption track if available, otherwise off
    if (activeLecture.captions.length > 0) {
      setCaptionLang(activeLecture.captions[0].lang);
    } else {
      setCaptionLang("off");
    }
    return () => {
      current = false;
    };
  }, [activeLecture?.id, bridge]);

  // Resolve caption URL when captionLang changes
  useEffect(() => {
    if (!activeLecture || captionLang === "off" || !bridge.get_media_url) {
      setCaptionUrl(null);
      return;
    }
    const track = activeLecture.captions.find((c) => c.lang === captionLang);
    if (!track) {
      setCaptionUrl(null);
      return;
    }
    let current = true;
    void bridge.get_media_url(track.path).then((res) => {
      if (current && res.ok) setCaptionUrl(res.url);
    });
    return () => {
      current = false;
    };
  }, [activeLecture?.id, captionLang, bridge]);

  // Apply playback speed to video element
  useEffect(() => {
    if (videoRef.current) videoRef.current.playbackRate = speed;
  }, [speed, videoUrl]);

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

  function goTo(index: number) {
    if (index < 0 || index >= flatLectures.length) return;
    void persistProgress(true);
    setActiveId(flatLectures[index].id);
  }

  // Keyboard shortcuts
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const tag = (event.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      const el = videoRef.current;
      if (!el) return;
      if (event.key === " ") {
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
        if (document.fullscreenElement) void document.exitFullscreen();
        else void el.requestFullscreen?.();
      } else if (event.key.toLowerCase() === "n") {
        goTo(activeIndex + 1);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeIndex, flatLectures.length]);

  const isWatched = activeLecture ? watched.has(activeLecture.id) : false;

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
        <div className="flex shrink-0 items-center gap-3">
          <span className="hidden font-mono text-[12px] text-muted tabular-nums sm:inline">
            {t("library.watched_progress", { watched: watched.size, total: course.lecture_count })}
          </span>
          <Button variant="secondary" onClick={() => void bridge.open_folder(course.folder)}>
            <FolderOpen className="h-4 w-4" aria-hidden="true" />
            {t("done.open_folder")}
          </Button>
        </div>
      </header>

      {/* Main split: video stage + lectures sidebar */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
        {/* Video & controls column */}
        <div className="scroll-region flex min-w-0 flex-1 flex-col gap-4 overflow-y-auto p-6">
          <div className="overflow-hidden rounded-panel border border-divider bg-black shadow-sm">
            {videoUrl ? (
              <video
                ref={videoRef}
                key={videoUrl}
                src={videoUrl}
                controls
                playsInline
                crossOrigin="anonymous"
                className="aspect-video w-full bg-black"
                onLoadedMetadata={(e) => {
                  const el = e.currentTarget;
                  el.playbackRate = speed;
                  const savedPos = activeLecture ? course.positions[activeLecture.id]?.position : 0;
                  if (savedPos && savedPos > 2 && el.duration && savedPos < el.duration - 5) {
                    el.currentTime = savedPos;
                  }
                }}
                onTimeUpdate={() => void persistProgress(false)}
                onPause={() => void persistProgress(true)}
                onEnded={() => {
                  void persistProgress(true, true);
                  if (activeIndex + 1 < flatLectures.length) {
                    setActiveId(flatLectures[activeIndex + 1].id);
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
            ) : (
              <div className="flex aspect-video w-full items-center justify-center text-caption text-muted">
                Loading video...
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
                <div className="flex items-center gap-1">
                  {SPEEDS.map((rate) => (
                    <button
                      key={rate}
                      type="button"
                      onClick={() => setSpeed(rate)}
                      className={`h-7 cursor-pointer rounded-control px-2.5 font-mono text-[12px] font-medium transition-colors ${
                        speed === rate ? "bg-accent text-on-accent" : "text-muted hover:bg-bg hover:text-text"
                      }`}
                    >
                      {rate}x
                    </button>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                  {/* Captions selector */}
                  {activeLecture.captions.length > 0 && (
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

                  {/* Mark watched toggle */}
                  <button
                    type="button"
                    onClick={() => void persistProgress(true, !isWatched)}
                    className={`inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-control px-3 text-[13px] font-medium transition-colors ${
                      isWatched
                        ? "bg-accent-soft text-accent-text"
                        : "border border-divider bg-bg text-text hover:border-strong"
                    }`}
                  >
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                    {isWatched ? t("player.watched") : t("player.mark_watched")}
                  </button>
                </div>
              </div>

              <p className="text-[12px] text-muted">{t("player.shortcuts")}</p>
            </div>
          )}
        </div>

        {/* Right playlist sidebar */}
        <aside
          aria-label={t("player.lectures")}
          className="scroll-region flex w-full shrink-0 flex-col border-t border-divider bg-surface/50 lg:w-[320px] lg:border-t-0 lg:border-l lg:overflow-y-auto"
        >
          <div className="flex items-center justify-between border-b border-divider px-4 py-3">
            <h2 className="text-[14px] font-semibold text-text">{t("player.lectures")}</h2>
            <span className="font-mono text-[12px] text-muted tabular-nums">
              {watched.size}/{course.lecture_count}
            </span>
          </div>
          <div className="flex flex-col divide-y divide-divider">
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
                            setActiveId(lecture.id);
                          }}
                          className={`flex w-full cursor-pointer items-start gap-2.5 px-4 py-2.5 text-left text-[13px] transition-colors ${
                            isCurrent ? "bg-accent-soft font-medium text-accent-text" : "text-text hover:bg-bg/70"
                          }`}
                        >
                          {done ? (
                            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-accent-text" aria-hidden="true" />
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
        </aside>
      </div>
    </main>
  );
}
