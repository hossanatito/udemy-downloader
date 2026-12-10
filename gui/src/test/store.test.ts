import type { BridgeEvent, PlannedLecture } from "../bridge/types";
import { course } from "../bridge/mock";
import { finishedCount, initialState, reduce, type State } from "../state/store";
import { chaptersOf, timeLeft } from "../screens/Download";
import { firstChoice } from "../screens/SignIn";
import { canGoBackTo } from "../components/TopBar";
import { optionsFor, selectedLectures } from "../screens/Course";

const plan: PlannedLecture[] = [
  { key: "1:1", chapter: "One", chapter_index: 1, title: "001 A", protected: false },
  { key: "1:2", chapter: "One", chapter_index: 1, title: "002 B", protected: true },
  { key: "2:1", chapter: "Two", chapter_index: 2, title: "001 C", protected: false },
];

function started(): State {
  return reduce(initialState, { type: "started", lectures: plan, folder: "C:\\out", at: 1000 });
}

const send = (state: State, ...events: BridgeEvent[]) => reduce(state, { type: "events", events });

describe("the download list", () => {
  it("starts with every lecture waiting, on the Download step", () => {
    const state = started();
    expect(state.step).toBe("download");
    expect(state.download!.lectures.map((lecture) => lecture.status)).toEqual(["waiting", "waiting", "waiting"]);
  });

  it("follows a lecture from start to finish", () => {
    let state = send(started(), { type: "lecture_started", key: "1:1", title: "001 A" });
    expect(state.download!.current).toBe("1:1");
    expect(state.download!.lectures[0].status).toBe("downloading");
    state = send(state, {
      type: "progress",
      key: "1:1",
      label: "001 A.mp4",
      percent: 40,
      downloaded_bytes: 40,
      total_bytes: 100,
      speed: 2048,
      eta: 3,
      run_bytes: 40,
    });
    expect(state.download!.lectures[0]).toMatchObject({ percent: 40, speed: 2048 });
    expect(state.download!.runBytes).toBe(40);
    state = send(state, { type: "lecture_finished", key: "1:1", result: "downloaded", reason: null });
    expect(state.download!.lectures[0]).toMatchObject({ status: "done", speed: null });
    expect(state.download!.current).toBeNull();
    expect(finishedCount(state.download!)).toBe(1);
  });

  it("maps every result to a status, with its reason", () => {
    const reason = { id: "download_failed", params: {} };
    const state = send(
      started(),
      { type: "lecture_finished", key: "1:2", result: "skipped_protected", reason: { id: "protected", params: {} } },
      { type: "lecture_finished", key: "2:1", result: "failed", reason },
      { type: "lecture_finished", key: "1:1", result: "already_present", reason: null },
    );
    expect(state.download!.lectures.map((lecture) => lecture.status)).toEqual(["already", "protected", "failed"]);
    expect(state.download!.lectures[2].reason).toEqual(reason);
  });

  it("marks the lecture that was running as stopped when a cancelled run ends", () => {
    let state = send(started(), { type: "lecture_started", key: "1:1", title: "001 A" });
    state = send(state, {
      type: "run_finished",
      downloaded: 0,
      already_present: 0,
      protected: 0,
      failed: [],
      cancelled: true,
      folder: "C:\\out",
      run_bytes: 0,
    });
    expect(state.step).toBe("done");
    expect(state.result!.cancelled).toBe(true);
    expect(state.download!.lectures[0].status).toBe("stopped");
  });

  it("keeps pause, connection and errors", () => {
    let state = send(started(), { type: "paused", paused: true }, { type: "connection", online: false });
    expect(state.download!.paused).toBe(true);
    expect(state.online).toBe(false);
    state = send(state, { type: "run_error", error: { id: "unexpected", params: {}, details: "x" } });
    expect(state.download!.error!.id).toBe("unexpected");
  });

  it("ignores lecture events when there is no download", () => {
    expect(send(initialState, { type: "lecture_started", key: "1:1", title: "x" })).toEqual(initialState);
  });

  it("tracks lecture sub-steps and background warning notices", () => {
    let state = send(started(), { type: "lecture_started", key: "1:1", title: "001 A" });
    expect(state.download!.lectures[0].phase).toBe("video");
    state = send(
      state,
      { type: "activity", key: "1:1", step: "captions", message: "", level: "info" },
      { type: "activity", key: "1:1", step: "warning", message: "Caption timed out, retrying...", level: "warning" },
    );
    expect(state.download!.lectures[0].phase).toBe("captions");
    expect(state.download!.notices).toHaveLength(1);
    expect(state.download!.notices[0]).toMatchObject({
      key: "1:1",
      title: "001 A",
      message: "Caption timed out, retrying...",
      level: "warning",
    });
  });
});

describe("time left", () => {
  it("waits for three lectures, then goes by the pace so far", () => {
    let state = started();
    expect(timeLeft(state.download!, 61_000)).toBeNull();
    state = send(
      state,
      { type: "lecture_finished", key: "1:1", result: "downloaded", reason: null },
      { type: "lecture_finished", key: "1:2", result: "downloaded", reason: null },
    );
    expect(timeLeft(state.download!, 61_000)).toBeNull();
    const four = reduce(initialState, {
      type: "started",
      lectures: [...plan, { ...plan[0], key: "3:1" }, { ...plan[0], key: "3:2" }, { ...plan[0], key: "3:3" }],
      folder: "",
      at: 0,
    });
    const done = send(
      four,
      ...["1:1", "1:2", "2:1"].map((key) => ({
        type: "lecture_finished" as const,
        key,
        result: "downloaded" as const,
        reason: null,
      })),
    );
    // three lectures in 6 minutes, three to go
    expect(timeLeft(done.download!, 360_000)).toBe("About 6 minutes left");
    // if 3 minutes of those 6 minutes were spent paused, active pace is 3 min for 3 lectures -> 3 minutes left
    const withPause = { ...done.download!, pausedMs: 180_000 };
    expect(timeLeft(withPause, 360_000)).toBe("About 3 minutes left");
  });

  it("sets playerJump and toggles paletteOpen cleanly", () => {
    const jumped = reduce(initialState, {
      type: "open_player",
      courseId: "watercolour-first-wash",
      lectureId: "1/001 Welcome.mp4",
      timestamp: 45,
    });
    expect(jumped.tab).toBe("library");
    expect(jumped.playerCourseId).toBe("watercolour-first-wash");
    expect(jumped.playerJump).toMatchObject({ lectureId: "1/001 Welcome.mp4", timestamp: 45 });

    const opened = reduce(jumped, { type: "palette", open: true });
    expect(opened.paletteOpen).toBe(true);
  });
});

describe("choices", () => {
  const browsers = [
    { id: "firefox", installed: false, recommended: true },
    { id: "edge", installed: true, recommended: false },
  ];

  it("starts with the browser that worked last, else Firefox, else the first one found", () => {
    expect(firstChoice("edge", browsers)).toBe("edge");
    expect(firstChoice("file", browsers)).toBe("file");
    expect(firstChoice(null, browsers)).toBe("edge");
    expect(firstChoice(null, [{ id: "firefox", installed: true, recommended: true }, browsers[1]])).toBe("firefox");
  });

  it("only goes back to finished steps, and never during a download", () => {
    expect(canGoBackTo("sign_in", "course", false)).toBe(true);
    expect(canGoBackTo("course", "done", false)).toBe(true);
    expect(canGoBackTo("sign_in", "download", true)).toBe(false);
    expect(canGoBackTo("done", "course", true)).toBe(false);
  });

  it("fills the course options from the settings", () => {
    const settings = {
      browser: "firefox",
      cookies_file: null,
      folder: "D:\\Kurse",
      quality: "720" as const,
      caption_language: "de",
      save_videos: true,
      save_captions: true,
      save_files: false,
      save_quizzes: false,
      h265: true,
      h265_encoder: "auto" as const,
      h265_crf: 28,
      h265_preset: "medium" as const,
      parallel: 6,
      parallel_lectures: 2,
      numbering: true,
      keep_vtt: false,
      id_as_course_name: false,
      theme: "system" as const,
    };
    const options = optionsFor(course, settings);
    expect(options).toMatchObject({ folder: "D:\\Kurse", quality: "720", caption_language: "de", parallel: 6 });
    expect(options.chapters).toEqual([1, 7, 17, 26, 38, 49]);
    expect(optionsFor(course, { ...settings, caption_language: "fr" }).caption_language).toBe("en");
    expect(selectedLectures(course, [1, 7])).toBe(14);
  });

  it("numbers chapters by their place in the course, not by the parser's index", () => {
    const rows = started().download!.lectures.map((lecture) => ({
      ...lecture,
      chapter_index: lecture.chapter_index * 7,
    }));
    const chapters = chaptersOf(rows, [7, 14]);
    expect(chapters.map((chapter) => [chapter.number, chapter.title, chapter.lectures.length])).toEqual([
      [1, "One", 2],
      [2, "Two", 1],
    ]);
  });
});
