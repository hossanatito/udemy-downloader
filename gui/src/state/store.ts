// The app's state: which tab/view is showing, what the bridge told us, persistent course history,
// library, live logs, and active download progress. Every change goes through reduce().

import type {
  AppState,
  BridgeError,
  BridgeEvent,
  Course,
  CourseHistory,
  LectureResult,
  LibraryCourse,
  LogEntry,
  PlannedLecture,
  Reason,
  Settings,
  UpdateInfo,
} from "../bridge/types";

export const STEPS = ["sign_in", "course", "download", "done"] as const;
export type Step = (typeof STEPS)[number];
export type View = "steps" | "settings" | "about";
export type Tab = "courses" | "library" | "settings" | "activity" | "about";

export type LectureStatus =
  | "waiting"
  | "downloading"
  | "done"
  | "already"
  | "protected"
  | "skipped"
  | "failed"
  | "stopped";

export type LecturePhase = "video" | "captions" | "files" | "encoding";

export type LectureRow = PlannedLecture & {
  status: LectureStatus;
  reason: Reason | null;
  percent: number | null;
  speed: number | null;
  phase: LecturePhase | null;
};

export type DownloadNotice = {
  id: number;
  key: string | null;
  title: string | null;
  message: string;
  level: "warning" | "error";
};

export type RunFinished = Extract<BridgeEvent, { type: "run_finished" }>;

export type Download = {
  courseId: string | null;
  courseTitle: string | null;
  lectures: LectureRow[];
  folder: string;
  current: string | null;
  runBytes: number;
  paused: boolean;
  pausedAt: number | null;
  pausedMs: number;
  error: BridgeError | null;
  notices: DownloadNotice[];
  startedAt: number;
};

export type PlayerJump = {
  lectureId: string;
  timestamp: number;
  nonce: number;
};

export type State = {
  app: AppState | null;
  settings: Settings | null;
  tab: Tab;
  view: View;
  step: Step;
  signedInAs: string | null;
  course: Course | null;
  courses: CourseHistory[];
  library: LibraryCourse[];
  playerCourseId: string | null;
  playerJump: PlayerJump | null;
  paletteOpen: boolean;
  shortcutsOpen: boolean;
  pendingPostAction: "sleep" | "shutdown" | null;
  logs: LogEntry[];
  download: Download | null;
  result: RunFinished | null;
  online: boolean;
  update: UpdateInfo | null;
  closeAsked: boolean;
};

export const initialState: State = {
  app: null,
  settings: null,
  tab: "courses",
  view: "steps",
  step: "sign_in",
  signedInAs: null,
  course: null,
  courses: [],
  library: [],
  playerCourseId: null,
  playerJump: null,
  paletteOpen: false,
  shortcutsOpen: false,
  pendingPostAction: null,
  logs: [],
  download: null,
  result: null,
  online: true,
  update: null,
  closeAsked: false,
};

export type Action =
  | { type: "loaded"; app: AppState }
  | { type: "settings"; settings: Settings }
  | { type: "tab"; tab: Tab }
  | { type: "view"; view: View }
  | { type: "step"; step: Step }
  | { type: "signed_in"; name: string }
  | { type: "signed_out" }
  | { type: "course"; course: Course | null }
  | { type: "courses"; courses: CourseHistory[] }
  | { type: "library"; library: LibraryCourse[] }
  | { type: "open_player"; courseId: string | null; lectureId?: string; timestamp?: number }
  | { type: "palette"; open: boolean }
  | { type: "shortcuts"; open: boolean }
  | { type: "post_action"; action: "sleep" | "shutdown" | null }
  | { type: "logs"; logs: LogEntry[] }
  | { type: "clear_logs" }
  | {
      type: "started";
      lectures: PlannedLecture[];
      folder: string;
      at: number;
      courseId?: string | null;
      courseTitle?: string | null;
      stayOnDashboard?: boolean;
    }
  | { type: "events"; events: BridgeEvent[] }
  | { type: "update"; update: UpdateInfo | null }
  | { type: "close_asked"; asked: boolean };

const STATUS: Record<LectureResult, LectureStatus> = {
  downloaded: "done",
  already_present: "already",
  skipped: "skipped",
  skipped_protected: "protected",
  failed: "failed",
  cancelled: "stopped",
};

/** Lectures that have an outcome, for "{done} of {total} lectures". */
export function finishedCount(download: Download): number {
  return download.lectures.filter((lecture) => lecture.status !== "waiting" && lecture.status !== "downloading").length;
}

function updateLecture(download: Download, key: string | null, change: Partial<LectureRow>): Download {
  if (key == null) return download;
  return {
    ...download,
    lectures: download.lectures.map((lecture) => (lecture.key === key ? { ...lecture, ...change } : lecture)),
  };
}

let noticeCounter = 0;

function makeDownload(
  lectures: PlannedLecture[],
  folder: string,
  at: number,
  courseId: string | null = null,
  courseTitle: string | null = null,
): Download {
  return {
    courseId,
    courseTitle,
    lectures: lectures.map((lecture) => ({
      ...lecture,
      status: "waiting",
      reason: null,
      percent: null,
      speed: null,
      phase: null,
    })),
    folder,
    current: null,
    runBytes: 0,
    paused: false,
    pausedAt: null,
    pausedMs: 0,
    error: null,
    notices: [],
    startedAt: at,
  };
}

function applyEvent(state: State, event: BridgeEvent): State {
  if (event.type === "connection") return { ...state, online: event.online };
  if (event.type === "courses_updated") return { ...state, courses: event.courses };
  if (event.type === "post_action") return { ...state, pendingPostAction: event.action };
  if (event.type === "log") {
    const logs = [...state.logs, event.entry].slice(-500);
    return { ...state, logs };
  }
  if (event.type === "queue_started") {
    const download = makeDownload(event.lectures, event.folder, Date.now(), event.course_id, event.title);
    const step = state.tab === "courses" && state.step === "done" ? "download" : state.step;
    return { ...state, download, result: null, step };
  }
  if (event.type === "run_finished") {
    // a lecture still marked as running when the run ends was stopped by Cancel
    const download = state.download && {
      ...state.download,
      current: null,
      runBytes: event.run_bytes,
      lectures: state.download.lectures.map((lecture) =>
        lecture.status === "downloading"
          ? { ...lecture, status: "stopped" as const, speed: null, phase: null }
          : lecture,
      ),
    };
    const watchingDownload = state.tab === "courses" && state.step === "download";
    return {
      ...state,
      download,
      result: event,
      step: watchingDownload ? "done" : state.step,
      view: watchingDownload ? "steps" : state.view,
      online: true,
    };
  }
  const download = state.download;
  if (!download) return state;
  switch (event.type) {
    case "lecture_started":
      return {
        ...state,
        download: {
          ...updateLecture(download, event.key, { status: "downloading", percent: null, phase: "video" }),
          current: event.key,
        },
      };
    case "progress": {
      const next = updateLecture(download, event.key, { percent: event.percent, speed: event.speed });
      return { ...state, download: { ...next, runBytes: event.run_bytes } };
    }
    case "activity": {
      if (event.step === "warning") {
        if (!event.message) return state;
        const lecture = download.lectures.find((item) => item.key === event.key);
        const notice: DownloadNotice = {
          id: ++noticeCounter,
          key: event.key,
          title: lecture?.title ?? null,
          message: event.message,
          level: event.level === "error" ? "error" : "warning",
        };
        const notices = [...download.notices, notice].slice(-20);
        return { ...state, download: { ...download, notices } };
      }
      const next = updateLecture(download, event.key, { phase: event.step, speed: null });
      return { ...state, download: next };
    }
    case "lecture_finished": {
      const status = STATUS[event.result];
      const next = updateLecture(download, event.key, {
        status,
        reason: event.reason,
        percent: status === "done" ? 100 : null,
        speed: null,
        phase: null,
      });
      return { ...state, download: { ...next, current: next.current === event.key ? null : next.current } };
    }
    case "run_error":
      return { ...state, download: { ...download, error: event.error, current: null } };
    case "paused": {
      const now = Date.now();
      if (event.paused) {
        return {
          ...state,
          download: { ...download, paused: true, pausedAt: download.pausedAt ?? now },
        };
      }
      const extraPaused = download.pausedAt != null ? Math.max(0, now - download.pausedAt) : 0;
      return {
        ...state,
        download: { ...download, paused: false, pausedAt: null, pausedMs: download.pausedMs + extraPaused },
      };
    }
  }
}

export function reduce(state: State, action: Action): State {
  switch (action.type) {
    case "loaded":
      return {
        ...state,
        app: action.app,
        settings: action.app.settings,
        courses: action.app.courses ?? state.courses,
      };
    case "settings":
      return { ...state, settings: action.settings };
    case "tab":
      return {
        ...state,
        tab: action.tab,
        view: action.tab === "settings" ? "settings" : action.tab === "about" ? "about" : "steps",
        playerCourseId: action.tab === "library" ? state.playerCourseId : null,
      };
    case "view":
      return {
        ...state,
        view: action.view,
        tab: action.view === "settings" ? "settings" : action.view === "about" ? "about" : "courses",
      };
    case "step":
      return { ...state, step: action.step, view: "steps", tab: "courses" };
    case "signed_in":
      return { ...state, signedInAs: action.name };
    case "signed_out":
      return { ...state, signedInAs: null, step: "sign_in", tab: "courses", view: "steps" };
    case "course":
      return { ...state, course: action.course };
    case "courses":
      return { ...state, courses: action.courses };
    case "library":
      return { ...state, library: action.library };
    case "open_player":
      return {
        ...state,
        tab: "library",
        view: "steps",
        playerCourseId: action.courseId,
        playerJump:
          action.courseId && action.lectureId
            ? { lectureId: action.lectureId, timestamp: action.timestamp ?? 0, nonce: Date.now() }
            : null,
      };
    case "palette":
      return { ...state, paletteOpen: action.open };
    case "shortcuts":
      return { ...state, shortcutsOpen: action.open };
    case "post_action":
      return { ...state, pendingPostAction: action.action };
    case "logs":
      return { ...state, logs: action.logs };
    case "clear_logs":
      return { ...state, logs: [] };
    case "started":
      return {
        ...state,
        tab: "courses",
        view: "steps",
        step: action.stayOnDashboard ? "course" : "download",
        result: null,
        download: makeDownload(
          action.lectures,
          action.folder,
          action.at,
          action.courseId ?? state.course?.id ?? null,
          action.courseTitle ?? state.course?.title ?? null,
        ),
      };
    case "events":
      return action.events.reduce(applyEvent, state);
    case "update":
      return { ...state, update: action.update };
    case "close_asked":
      return { ...state, closeAsked: action.asked };
  }
}
