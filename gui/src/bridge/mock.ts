// A stand-in for the Python bridge that replays a made-up course, so the screens can be built and reviewed
// without signing in. It follows the contract in types.ts and sends events the same way bridge.py does.
//
// Pick a situation with ?scenario= in the address:
//   (none)          everything works; one lecture fails once, two are protected
//   signed-out      the first sign in check says you're not signed in
//   chrome-locked   reading the sign in from Chrome or Edge fails
//   not-enrolled    loading a course says it isn't in your account
//   blocked         loading a course says Udemy isn't answering
//   offline         the connection drops for a few seconds in the middle of the download
//   run-error       the download stops with an unexpected error
//   empty-folder    choosing a folder is cancelled
//   first-run       the welcome screen (prerequisites check) opens before Sign in
//   first-run-missing  the same, with FFmpeg missing until Check again
//   update          a newer version is available
// ?speed=4 makes everything four times faster, ?step=course|download|done starts further in (see App.tsx).

import type {
  About,
  AppState,
  Bridge,
  BridgeEvent,
  Course,
  CourseHistory,
  DownloadOptions,
  LibraryCourse,
  LogEntry,
  PlannedLecture,
  Settings,
} from "./types";

// read when the mock is created, so a test can set the address first
let scenario = "";
let speed = 1;

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms / speed));

const CHAPTERS: [string, string[]][] = [
  [
    "Materials and setup",
    ["Welcome", "Paper, weight and texture", "Brushes you need", "Pigments and palettes", "Setting up your desk"],
  ],
  [
    "Flat and graded washes",
    [
      "Why washes matter",
      "Loading the brush",
      "A first flat wash",
      "Mixing enough paint",
      "Fixing streaks",
      "Mixing a flat wash",
      "Tilting the board",
      "Graded wash in one pass",
      "Variegated wash",
    ],
  ],
  [
    "Wet on wet",
    [
      "Reading the shine",
      "Dropping in colour",
      "Soft edges",
      "Blooms on purpose",
      "Timing practice",
      "Controlling backruns",
      "A misty landscape",
      "Wet on wet review",
    ],
  ],
  [
    "Skies and water",
    [
      "Clear skies",
      "Clouds with tissue",
      "Sunset glazes",
      "Still water",
      "Reflections",
      "Moving water",
      "Rain",
      "Snow scenes",
      "Night skies",
      "Storm study",
      "Skies review",
    ],
  ],
  [
    "Botanical studies",
    [
      "Leaves in three values",
      "Petals and veins",
      "Stems and thorns",
      "Layering greens",
      "Whites without white",
      "Roses",
      "Tulips",
      "Ferns",
      "Bark",
      "Botanical review",
    ],
  ],
  [
    "Finishing a painting",
    ["Fixing hard edges", "Washes on toned paper", "Lifting colour", "Final details", "Signing and storing"],
  ],
];

// Like the parser's chapter_index, a chapter's index counts the curriculum items before it, so it isn't its
// number: chapter 2 here is index 7. The screens number chapters by position.
const INDEXES = CHAPTERS.map(
  (_, c) => 1 + CHAPTERS.slice(0, c).reduce((sum, [, lectures]) => sum + lectures.length + 1, 0),
);

function key(chapterIndex: number, lecture: number) {
  return `${chapterIndex}:${lecture}`;
}

/** The key of a lecture by chapter number and lecture number, both counted from 1. */
function at(chapter: number, lecture: number) {
  return key(INDEXES[chapter - 1], lecture);
}

const PROTECTED = new Set([at(2, 9), at(4, 6)]);
const FAILS_ONCE = new Set([at(2, 5)]);
const SKIPPED = new Set([at(6, 5)]); // "This lecture has no video to save."

function number(n: number) {
  return String(n).padStart(3, "0");
}

export const course: Course = {
  title: "Watercolour from the First Wash",
  url: "https://www.udemy.com/course/watercolour-first-wash/",
  image: "./sample-course.jpg",
  chapters: CHAPTERS.map(([title, lectures], c) => ({
    index: INDEXES[c],
    title,
    lectures: lectures.map((lecture, l) => ({
      key: key(INDEXES[c], l + 1),
      title: `${number(l + 1)} ${lecture}`,
      kind: "lecture",
      protected: PROTECTED.has(key(INDEXES[c], l + 1)),
      duration: 240 + ((c * 7 + l * 3) % 6) * 90,
    })),
  })),
  lecture_count: CHAPTERS.reduce((sum, [, lectures]) => sum + lectures.length, 0),
  protected_count: PROTECTED.size,
  total_duration_seconds: CHAPTERS.reduce(
    (sum, [, lectures], c) =>
      sum +
      lectures.reduce(
        (acc, _, l) => (PROTECTED.has(key(INDEXES[c], l + 1)) ? acc : acc + 240 + ((c * 7 + l * 3) % 6) * 90),
        0,
      ),
    0,
  ),
  caption_languages: [
    { code: "en", label: "English" },
    { code: "de", label: "Deutsch" },
    { code: "es", label: "Español" },
  ],
  default_caption_language: "en",
};

// a size between 40 and 180 MB that stays the same for a lecture
function sizeOf(lectureKey: string) {
  let hash = 7;
  for (const char of lectureKey) hash = (hash * 31 + char.charCodeAt(0)) % 9973;
  return Math.round((40 + (hash % 140)) * 1024 * 1024 + hash * 997);
}

function send(events: BridgeEvent[]) {
  window.__youdemall?.receive(events);
}

export function createMockBridge(): Bridge {
  const params = new URLSearchParams(location.search);
  scenario = params.get("scenario") ?? "";
  speed = Number(params.get("speed") ?? "1") || 1;
  let settings: Settings = {
    browser: null,
    cookies_file: null,
    portal: "www",
    folder: "C:\\Users\\Maren\\Videos",
    quality: "best",
    caption_language: null,
    save_videos: true,
    save_captions: true,
    save_files: true,
    save_quizzes: false,
    h265: false,
    h265_encoder: "auto",
    h265_crf: 28,
    h265_preset: "medium",
    parallel: 4,
    parallel_lectures: 2,
    speed_limit: "unlimited",
    post_download_action: "notify",
    min_free_mb: 500,
    numbering: false,
    keep_vtt: false,
    id_as_course_name: false,
    player_speed: 1,
    player_autoplay: true,
    extra_library_folders: [],
    theme: "system",
    onboarded: !scenario.startsWith("first-run"),
  };
  let prerequisiteChecks = 0;
  let signInAttempts = 0;
  let signedIn = false;
  let running = false;
  let paused = false;
  let cancelled = false;
  let lastOptions: DownloadOptions | null = null;
  const saved = new Set<string>();
  const failedOnce = new Set<string>();
  let history: CourseHistory[] = [];
  let logs: LogEntry[] = [
    {
      id: 1,
      timestamp: "12:00:00",
      level: "INFO",
      logger: "udemy-downloader.gui",
      message: "YouDemall Offline 1.6.0 started",
    },
  ];
  const watchProgress: Record<
    string,
    {
      last_lecture: string | null;
      last_watched_at: number;
      positions: Record<string, { position: number; duration: number }>;
      watched: string[];
    }
  > = {};
  // ?scenario=library: a filled library with courses in every progress state
  if (scenario === "library") {
    const now = Date.now();
    const seeds: [string, string, number][] = [
      ["bookbinding-by-hand", "Bookbinding by Hand: Coptic and Japanese Stab Stitch", 5],
      ["field-recording", "Field Recording for Beginners", 13],
      ["linocut-printmaking", "Linocut Printmaking from Sketch to Print", 9],
      ["sourdough-at-home", "Sourdough at Home", 0],
    ];
    seeds.forEach(([id, title, watched], i) => {
      history.push({
        id,
        url: `https://www.udemy.com/course/${id}/`,
        title,
        image: null,
        folder: `C:\\Users\\you\\Videos\\Udemy\\${title}`,
        status: "finished",
        total_lectures: 13,
        downloaded: 13,
        already_present: 0,
        protected: 0,
        failed: 0,
        run_bytes: (380 + i * 140) * 1024 * 1024,
        added_at: now - (i + 2) * 86_400_000,
        updated_at: now - (i + 2) * 86_400_000,
      });
      if (watched > 0) {
        watchProgress[id] = {
          last_lecture: null,
          last_watched_at: now - (i + 1) * 3_600_000,
          positions: {},
          watched: Array.from({ length: watched }, (_, n) => `lecture-${n + 1}`),
        };
      }
    });
  }
  const notesByCourse: Record<
    string,
    Record<string, { id: string; timestamp: number; text: string; created_at: number }[]>
  > = {};

  function pushLog(level: string, message: string) {
    const entry: LogEntry = {
      id: logs.length + 1,
      timestamp: new Date().toTimeString().slice(0, 8),
      level,
      logger: "udemy-downloader",
      message,
    };
    logs = [...logs, entry].slice(-500);
    send([{ type: "log", entry }]);
  }

  const failure = (id: string, params: Record<string, string> = {}) => ({
    ok: false as const,
    error: { id, params, details: `Traceback (most recent call last):\n  mock: ${id}` },
  });

  async function holdWhilePaused() {
    while (paused && !cancelled) await wait(100);
  }

  async function run(plan: PlannedLecture[], folder: string) {
    running = true;
    cancelled = false;
    paused = false;
    let runBytes = 0;
    let downloaded = 0;
    let already = 0;
    let protectedCount = 0;
    const failed: { key: string; title: string; reason: { id: string; params: Record<string, string> } }[] = [];
    try {
      for (const [position, lecture] of plan.entries()) {
        await holdWhilePaused();
        if (cancelled) break;
        if (scenario === "offline" && position === 4) {
          send([{ type: "connection", online: false }]);
          await wait(4000);
          send([{ type: "connection", online: true }]);
        }
        if (scenario === "run-error" && position === 6) {
          send([{ type: "run_error", error: failure("unexpected").error }]);
          return;
        }
        send([{ type: "lecture_started", key: lecture.key, title: lecture.title }]);
        await wait(120);
        if (lecture.protected) {
          protectedCount++;
          send([
            {
              type: "lecture_finished",
              key: lecture.key,
              result: "skipped_protected",
              reason: { id: "protected", params: {} },
            },
          ]);
          continue;
        }
        if (saved.has(lecture.key)) {
          already++;
          send([{ type: "lecture_finished", key: lecture.key, result: "already_present", reason: null }]);
          continue;
        }
        if (SKIPPED.has(lecture.key)) {
          send([
            {
              type: "lecture_finished",
              key: lecture.key,
              result: "skipped",
              reason: { id: "video_missing", params: {} },
            },
          ]);
          continue;
        }
        const total = sizeOf(lecture.key);
        const failsNow = FAILS_ONCE.has(lecture.key) && !failedOnce.has(lecture.key);
        const steps = 14;
        let stopped = false;
        for (let step = 1; step <= steps; step++) {
          await wait(110);
          if (cancelled) {
            stopped = true;
            break;
          }
          if (failsNow && step === 6) break;
          const done = Math.round((total * step) / steps);
          const speedNow = 3.6 * 1024 * 1024 + (step % 4) * 400 * 1024;
          send([
            {
              type: "progress",
              key: lecture.key,
              label: `${lecture.title}.mp4`,
              percent: (100 * step) / steps,
              downloaded_bytes: done,
              total_bytes: total,
              speed: speedNow,
              eta: Math.round((total - done) / speedNow),
              run_bytes: runBytes + done,
            },
          ]);
        }
        if (stopped) {
          send([{ type: "lecture_finished", key: lecture.key, result: "cancelled", reason: null }]);
          break;
        }
        if (failsNow) {
          failedOnce.add(lecture.key);
          const reason = { id: "download_failed", params: {} };
          failed.push({ key: lecture.key, title: lecture.title, reason });
          send([{ type: "lecture_finished", key: lecture.key, result: "failed", reason }]);
          continue;
        }
        runBytes += total;
        saved.add(lecture.key);
        downloaded++;
        send([{ type: "lecture_finished", key: lecture.key, result: "downloaded", reason: null }]);
      }
      const status = cancelled ? "stopped" : failed.length ? "failed" : "finished";
      history = history.map((item) =>
        item.id === "watercolour-first-wash"
          ? {
              ...item,
              status,
              downloaded,
              already_present: already,
              protected: protectedCount,
              failed: failed.length,
              run_bytes: runBytes,
              updated_at: Date.now(),
            }
          : item,
      );
      send([
        {
          type: "run_finished",
          course_id: "watercolour-first-wash",
          downloaded,
          already_present: already,
          protected: protectedCount,
          failed,
          cancelled,
          folder,
          run_bytes: runBytes,
        },
        { type: "courses_updated", courses: history },
      ]);
      pushLog("INFO", `Finished download: ${downloaded} saved, ${failed.length} failed`);
    } finally {
      running = false;
    }
  }

  function plan(options: DownloadOptions): PlannedLecture[] {
    const chapters = options.chapters ?? course.chapters.map((c) => c.index);
    const selected = options.lectures ? new Set(options.lectures) : null;
    return course.chapters
      .filter((chapter) => chapters.includes(chapter.index))
      .flatMap((chapter) =>
        chapter.lectures
          .filter((lecture) => !selected || selected.has(lecture.key))
          .map((lecture) => ({
            key: lecture.key,
            chapter: chapter.title,
            chapter_index: chapter.index,
            title: lecture.title,
            protected: lecture.protected,
          })),
      );
  }

  async function start(options: DownloadOptions) {
    const chapters = options.chapters ?? course.chapters.map((c) => c.index);
    if (!chapters.length || (options.lectures && !options.lectures.length)) return failure("nothing_selected");
    if (running) return failure("unexpected");
    lastOptions = { ...options, chapters };
    settings = { ...settings, ...options, folder: options.folder || settings.folder };
    const lectures = plan({ ...options, chapters });
    const folder = `${options.folder || settings.folder}\\watercolour-first-wash`;
    const now = Date.now();
    const record: CourseHistory = {
      id: "watercolour-first-wash",
      url: course.url,
      title: course.title,
      image: course.image,
      folder,
      status: "downloading",
      total_lectures: lectures.length,
      downloaded: 0,
      already_present: 0,
      protected: 0,
      failed: 0,
      run_bytes: 0,
      added_at: now,
      updated_at: now,
      last_options: lastOptions,
    };
    history = [record, ...history.filter((c) => c.id !== record.id)];
    send([{ type: "courses_updated", courses: history }]);
    pushLog("INFO", `Download started: ${lectures.length} lectures into ${folder}`);
    void run(lectures, folder);
    return { ok: true as const, queued: false, course_id: record.id, lectures, folder };
  }

  function mockLibrary(): LibraryCourse[] {
    const blank = { last_lecture: null, last_watched_at: 0, positions: {}, watched: [] as string[] };
    return history
      .filter((item) => item.status === "finished" || item.downloaded > 0)
      .map((item) => ({ item, prog: watchProgress[item.id] ?? blank }))
      .map(({ item, prog }) => ({
        id: item.id,
        title: item.title,
        url: item.url,
        image: item.image,
        folder: item.folder,
        chapters: course.chapters.slice(0, 2).map((ch, idx) => ({
          index: idx + 1,
          title: ch.title,
          lectures: ch.lectures
            .filter((lec) => !lec.protected)
            .map((lec) => ({
              id: `${idx + 1}/${lec.title}.mp4`,
              title: lec.title,
              path: `${item.folder}\\${lec.title}.mp4`,
              size_bytes: sizeOf(lec.key),
              captions: [{ lang: "en", label: "EN", path: `${item.folder}\\${lec.title}.en.vtt` }],
            })),
          resources:
            idx === 0
              ? [
                  {
                    name: "Watercolour-Supply-Checklist.pdf",
                    path: `${item.folder}\\Watercolour-Supply-Checklist.pdf`,
                    size_bytes: 420 * 1024,
                    ext: ".pdf",
                  },
                  {
                    name: "Paper-Weight-Comparison.png",
                    path: `${item.folder}\\Paper-Weight-Comparison.png`,
                    size_bytes: 1280 * 1024,
                    ext: ".png",
                  },
                ]
              : [],
        })),
        lecture_count: 13,
        watched_count: prog.watched.length,
        total_bytes: item.run_bytes || 520 * 1024 * 1024,
        last_lecture: prog.last_lecture,
        last_watched_at: prog.last_watched_at,
        watched: prog.watched,
        positions: prog.positions,
        updated_at: item.updated_at,
      }));
  }

  return {
    async get_state(): Promise<AppState> {
      await wait(150);
      return {
        version: "1.6.1",
        settings,
        browsers: [
          { id: "firefox", name: "Firefox", installed: true, recommended: true },
          { id: "edge", name: "Microsoft Edge", installed: true, recommended: false },
          { id: "chrome", name: "Google Chrome", installed: true, recommended: false },
          { id: "brave", name: "Brave", installed: false, recommended: false },
          { id: "opera", name: "Opera", installed: false, recommended: false },
          { id: "opera_gx", name: "Opera GX", installed: false, recommended: false },
          { id: "vivaldi", name: "Vivaldi", installed: false, recommended: false },
          { id: "chromium", name: "Chromium", installed: false, recommended: false },
          { id: "librewolf", name: "LibreWolf", installed: false, recommended: false },
        ],
        system_language: "en",
        courses: history,
      };
    },
    async list_browsers() {
      return (await this.get_state()).browsers;
    },
    async save_settings(changes) {
      settings = { ...settings, ...changes } as Settings;
      return { settings, rejected: [] };
    },
    async reset_settings() {
      settings = {
        ...settings,
        quality: "best",
        theme: "system",
        folder: "C:\\Users\\Maren\\Videos",
        h265: false,
        h265_encoder: "auto",
        h265_crf: 28,
        h265_preset: "medium",
        parallel: 4,
        parallel_lectures: 2,
        numbering: false,
        keep_vtt: false,
        id_as_course_name: false,
      };
      return { settings, rejected: [] };
    },
    async choose_cookies_file() {
      await wait(300);
      return "C:\\Users\\Maren\\Downloads\\cookies.txt";
    },
    async check_sign_in(browser) {
      await wait(900);
      signInAttempts++;
      if (scenario === "signed-out" && signInAttempts === 1) return failure("signed_out", { browser: nameOf(browser) });
      if (scenario === "chrome-locked" && (browser === "chrome" || browser === "edge"))
        return failure("browser_unreadable", { browser: nameOf(browser) });
      signedIn = true;
      settings = { ...settings, browser };
      pushLog("INFO", `Signed in with ${browser}`);
      return { ok: true as const, name: "Maren Okafor" };
    },
    async load_course(url) {
      await wait(1400);
      if (!signedIn) return failure("signed_out", { browser: "your browser" });
      if (!/udemy\.com\/course\//.test(url)) return failure("not_a_course_link");
      if (scenario === "not-enrolled") return failure("not_enrolled");
      if (scenario === "blocked") return failure("blocked");
      const now = Date.now();
      const existing = history.find((item) => item.id === "watercolour-first-wash");
      const savedEntry: CourseHistory = {
        id: "watercolour-first-wash",
        url: course.url,
        title: course.title,
        image: course.image,
        folder: existing?.folder ?? "",
        status:
          existing && (existing.status === "downloading" || existing.status === "queued") ? existing.status : "ready",
        total_lectures: course.lecture_count,
        downloaded: existing?.downloaded ?? 0,
        already_present: existing?.already_present ?? 0,
        protected: course.protected_count,
        failed: existing?.failed ?? 0,
        run_bytes: existing?.run_bytes ?? 0,
        added_at: existing?.added_at ?? now,
        updated_at: now,
      };
      history = [savedEntry, ...history.filter((c) => c.id !== savedEntry.id)];
      send([{ type: "courses_updated", courses: history }]);
      pushLog("INFO", `Loaded course: ${course.title}`);
      return { ok: true as const, course: { ...course, id: "watercolour-first-wash" } };
    },
    async list_enrolled_courses() {
      await wait(400);
      if (!signedIn) return failure("signed_out", { browser: "your browser" });
      return {
        ok: true as const,
        courses: [
          {
            id: "900001",
            slug: "watercolour-first-wash",
            title: course.title,
            url: course.url,
            image_url: course.image,
            instructor: "Clara Lindholm",
            completion_ratio: 42,
            archived: false,
            source: "enrolled",
          },
          {
            id: "900002",
            slug: "sketching-everyday-light",
            title: "Sketching Everyday Light & Shadow",
            url: "https://www.udemy.com/course/sketching-everyday-light/",
            image_url: course.image,
            instructor: "Tomasz Kowalski",
            completion_ratio: 100,
            archived: false,
            source: "subscription",
          },
        ],
      };
    },
    async get_course_details() {
      return { ok: true as const, course: { ...course, id: "watercolour-first-wash" } };
    },
    async choose_folder() {
      await wait(300);
      if (scenario === "empty-folder") return null;
      return { folder: "D:\\Kurse", free: 412.6 * 1024 ** 3 };
    },
    async free_space() {
      return { free: 212.4 * 1024 ** 3 };
    },
    start_download: start,
    async retry_failed() {
      if (!lastOptions) return failure("unexpected");
      return start(lastOptions);
    },
    async pause() {
      paused = true;
      send([{ type: "paused", paused: true }]);
    },
    async resume() {
      paused = false;
      send([{ type: "paused", paused: false }]);
    },
    async cancel() {
      cancelled = true;
      paused = false;
    },
    async cancel_all() {
      cancelled = true;
      paused = false;
      history = history.map((item) => (item.status === "queued" ? { ...item, status: "ready" } : item));
      send([{ type: "courses_updated", courses: history }]);
      return { ok: true as const, courses: history };
    },
    async move_queued(_course_id, _direction) {
      return { ok: true as const, queue: history.filter((item) => item.status === "queued").map((i) => i.id) };
    },
    async is_downloading() {
      return running;
    },
    async open_folder() {},
    async open_file() {
      return { ok: true as const };
    },
    async get_courses() {
      return history;
    },
    async remove_course(course_id) {
      history = history.filter((item) => item.id !== course_id);
      send([{ type: "courses_updated", courses: history }]);
      return { ok: true as const, courses: history };
    },
    async clear_history() {
      history = history.filter(
        (item) => item.status === "downloading" || item.status === "queued" || item.status === "ready",
      );
      send([{ type: "courses_updated", courses: history }]);
      return { ok: true as const, courses: history };
    },
    async get_library() {
      return mockLibrary();
    },
    async save_watch_progress(course_id, lecture_id, position, duration, watched) {
      const current = watchProgress[course_id] ?? {
        last_lecture: null,
        last_watched_at: 0,
        positions: {},
        watched: [],
      };
      const watchedSet = new Set(current.watched);
      if (watched === true || (watched == null && duration > 0 && position / duration >= 0.9)) {
        watchedSet.add(lecture_id);
      } else if (watched === false) {
        watchedSet.delete(lecture_id);
      }
      const next = {
        last_lecture: lecture_id,
        last_watched_at: Date.now(),
        positions: { ...current.positions, [lecture_id]: { position, duration } },
        watched: [...watchedSet],
      };
      watchProgress[course_id] = next;
      return { ok: true as const, progress: next };
    },
    async get_media_url(path) {
      // a same-origin address, so a screenshot script can serve a sample file for it
      return { ok: true as const, url: `/mock-media/${encodeURIComponent(path.split("\\").pop() ?? path)}` };
    },
    async get_transcript() {
      return {
        ok: true as const,
        cues: [
          { start: 0, end: 4.5, text: "Welcome to Watercolour from the First Wash." },
          { start: 4.5, end: 11.2, text: "Today we set up our brushes, cold-press paper, and clean water jars." },
          {
            start: 11.2,
            end: 18.6,
            text: "Keep two jars on your desk: one for rinsing pigment and one for clean washes.",
          },
          {
            start: 18.6,
            end: 26.0,
            text: "Tape your 300gsm cotton sheet firmly along all four edges so it stays flat.",
          },
          {
            start: 26.0,
            end: 34.4,
            text: "Tilt the drawing board roughly fifteen degrees to let gravity pull the bead down.",
          },
        ],
      };
    },
    async search_transcripts(query) {
      const needle = query.trim().toLowerCase();
      if (needle.length < 2) return [];
      const lib = mockLibrary();
      return lib.flatMap((c) =>
        c.chapters.flatMap((ch) =>
          ch.lectures
            .filter((l) => l.title.toLowerCase().includes(needle))
            .map((l) => ({
              course_id: c.id,
              course_title: c.title,
              lecture_id: l.id,
              lecture_title: l.title,
              chapter_title: ch.title,
              timestamp: 0,
              snippet: l.title,
              match_in: "title" as const,
            })),
        ),
      );
    },
    async get_notes(course_id) {
      return notesByCourse[course_id] ?? {};
    },
    async add_note(course_id, lecture_id, timestamp, text) {
      const note = { id: String(Date.now()), timestamp, text: text.trim(), created_at: Date.now() };
      const byLec = notesByCourse[course_id] ?? {};
      byLec[lecture_id] = [...(byLec[lecture_id] ?? []), note];
      notesByCourse[course_id] = byLec;
      return { ok: true as const, note, notes: { ...byLec } };
    },
    async delete_note(course_id, lecture_id, note_id) {
      const byLec = notesByCourse[course_id] ?? {};
      byLec[lecture_id] = (byLec[lecture_id] ?? []).filter((n) => n.id !== note_id);
      notesByCourse[course_id] = byLec;
      return { ok: true as const, notes: { ...byLec } };
    },
    async export_notes(course_id, course_title) {
      const markdown = `# ${course_title ?? course_id} - Study Notes\n`;
      await navigator.clipboard?.writeText(markdown).catch(() => undefined);
      return { ok: true as const, markdown };
    },
    async delete_course_files(course_id) {
      history = history.map((item) =>
        item.id === course_id ? { ...item, status: "ready", downloaded: 0, already_present: 0, folder: "" } : item,
      );
      send([{ type: "courses_updated", courses: history }]);
      return { ok: true as const, library: mockLibrary(), courses: history };
    },
    async add_library_folder() {
      const next = [...(settings.extra_library_folders ?? []), "E:\\Archive\\Courses"];
      settings = { ...settings, extra_library_folders: next };
      return { settings, library: mockLibrary() };
    },
    async remove_library_folder(folder) {
      settings = {
        ...settings,
        extra_library_folders: (settings.extra_library_folders ?? []).filter((f) => f !== folder),
      };
      return { settings, library: mockLibrary() };
    },
    async export_backup() {
      return { ok: true as const, path: "C:\\Users\\Maren\\AppData\\Local\\YouDemall Offline\\backups\\backup.zip" };
    },
    async get_logs() {
      return logs;
    },
    async clear_logs() {
      logs = [];
    },
    async copy_logs() {
      const text = logs.map((e) => `[${e.timestamp}] [${e.level}] ${e.message}`).join("\n");
      await navigator.clipboard?.writeText(text).catch(() => undefined);
      return { text };
    },
    async about(): Promise<About> {
      return {
        version: "1.6.1",
        log_folder: "C:\\Users\\Maren\\AppData\\Local\\YouDemall Offline\\logs",
        tools: [
          {
            name: "FFmpeg",
            version: "8.1.2 (essentials build by Gyan Doshi)",
            licence: "GPL v3 (includes libx265)",
            homepage: "https://ffmpeg.org",
            source: "https://github.com/FFmpeg/FFmpeg/tree/n8.1.2",
            licence_files: ["FFmpeg-LICENSE.txt"],
          },
          {
            name: "aria2",
            version: "1.37.0",
            licence: "GPL v2 or later",
            homepage: "https://aria2.github.io",
            source: "https://github.com/aria2/aria2/tree/release-1.37.0",
            licence_files: ["aria2-COPYING.txt", "aria2-LICENSE.OpenSSL.txt"],
          },
          {
            name: "yt-dlp",
            version: "2026.12.06",
            licence: "Unlicense",
            homepage: "https://github.com/yt-dlp/yt-dlp",
            source: "https://github.com/yt-dlp/yt-dlp/tree/2026.12.06",
            licence_files: [],
          },
        ],
      };
    },
    async open_licence() {},
    async open_url() {},
    async open_log_folder() {},
    async copy_details() {
      const text =
        "YouDemall Offline 1.6.1\nLog file: C:\\Users\\Maren\\AppData\\Local\\YouDemall Offline\\logs\\2026-12-09-10-41-07.log";
      await navigator.clipboard?.writeText(text).catch(() => undefined);
      return { text };
    },
    async check_update_now() {
      await wait(900);
      const update =
        scenario === "update"
          ? { version: "2.0.0", url: "https://github.com/hossanatito/udemy-downloader/releases/latest" }
          : null;
      return { ok: true as const, current: "1.6.1", update };
    },
    async sign_out() {
      await wait(400);
      if (running) return failure("sign_out_busy");
      signedIn = false;
      settings = { ...settings, browser: null, cookies_file: null };
      pushLog("INFO", "Signed out: the saved sign in was cleared");
      return { ok: true as const, settings };
    },
    async check_prerequisites() {
      await wait(900);
      prerequisiteChecks++;
      const ffmpegMissing = scenario === "first-run-missing" && prerequisiteChecks === 1;
      const items = [
        {
          id: "python",
          name: "Python",
          ok: true,
          detail: "3.13.1, built into the app",
          required: true,
          url: "https://www.python.org/downloads/",
        },
        {
          id: "ffmpeg",
          name: "FFmpeg",
          ok: !ffmpegMissing,
          detail: ffmpegMissing ? "Not found" : "8.1.2, built into the app",
          required: true,
          url: "https://ffmpeg.org/download.html",
        },
        {
          id: "aria2c",
          name: "aria2",
          ok: true,
          detail: "1.37.0, built into the app",
          required: true,
          url: "https://github.com/aria2/aria2/releases/latest",
        },
        {
          id: "ytdlp",
          name: "yt-dlp",
          ok: true,
          detail: "2026.11.27, built into the app",
          required: true,
          url: "https://github.com/yt-dlp/yt-dlp/releases/latest",
        },
        {
          id: "browser",
          name: "A supported web browser",
          ok: true,
          detail: "Firefox, Microsoft Edge, Google Chrome",
          required: true,
          url: "https://www.mozilla.org/firefox/new/",
        },
        {
          id: "internet",
          name: "Internet connection",
          ok: true,
          detail: "Udemy can be reached",
          required: true,
          url: null,
        },
        {
          id: "disk",
          name: "Free disk space",
          ok: true,
          detail: `214.6 GB free in ${settings.folder}`,
          required: false,
          url: null,
        },
      ];
      return { ready: items.every((item) => !item.required || item.ok), items };
    },
    async check_update() {
      if (scenario === "update") {
        return { version: "2.0.0", url: "https://github.com/hossanatito/udemy-downloader/releases/latest" };
      }
      return null;
    },
    async check_course_updates(course_id) {
      await wait(350);
      return {
        ok: true as const,
        course_id,
        new_count: 2,
        new_keys: [at(1, 4), at(1, 5)],
        total_lectures: course.lecture_count,
      };
    },
    async install_update(_installer_url, _checksums_url, fallback_url) {
      await wait(300);
      if (fallback_url) await this.open_url(fallback_url);
      return { ok: true as const, launched: false };
    },
    async run_post_action() {
      return { ok: true };
    },
  };
}

function nameOf(browser: string) {
  return { firefox: "Firefox", edge: "Microsoft Edge", chrome: "Google Chrome" }[browser] ?? browser;
}
