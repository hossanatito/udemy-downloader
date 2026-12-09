// The app's state: which step is showing, what the bridge told us, and the download list. Every change goes
// through reduce(), including the events Python pushes with window.__youdemall.receive().

import type {
  AppState,
  BridgeError,
  BridgeEvent,
  Course,
  LectureResult,
  PlannedLecture,
  Reason,
  Settings,
  UpdateInfo,
} from "../bridge/types";

export const STEPS = ["sign_in", "course", "download", "done"] as const;
export type Step = (typeof STEPS)[number];
export type View = "steps" | "settings" | "about";

export type LectureStatus =
  | "waiting"
  | "downloading"
  | "done"
  | "already"
  | "protected"
  | "skipped"
  | "failed"
  | "stopped";

export type LectureRow = PlannedLecture & {
  status: LectureStatus;
  reason: Reason | null;
  percent: number | null;
  speed: number | null;
};

export type RunFinished = Extract<BridgeEvent, { type: "run_finished" }>;

export type Download = {
  lectures: LectureRow[];
  folder: string;
  current: string | null;
  runBytes: number;
  paused: boolean;
  error: BridgeError | null;
  startedAt: number;
};

export type State = {
  app: AppState | null;
  settings: Settings | null;
  view: View;
  step: Step;
  signedInAs: string | null;
  course: Course | null;
  download: Download | null;
  result: RunFinished | null;
  online: boolean;
  update: UpdateInfo | null;
  closeAsked: boolean;
};

export const initialState: State = {
  app: null,
  settings: null,
  view: "steps",
  step: "sign_in",
  signedInAs: null,
  course: null,
  download: null,
  result: null,
  online: true,
  update: null,
  closeAsked: false,
};

export type Action =
  | { type: "loaded"; app: AppState }
  | { type: "settings"; settings: Settings }
  | { type: "view"; view: View }
  | { type: "step"; step: Step }
  | { type: "signed_in"; name: string }
  | { type: "course"; course: Course | null }
  | { type: "started"; lectures: PlannedLecture[]; folder: string; at: number }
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

function applyEvent(state: State, event: BridgeEvent): State {
  if (event.type === "connection") return { ...state, online: event.online };
  if (event.type === "run_finished") {
    // a lecture still marked as running when the run ends was stopped by Cancel
    const download = state.download && {
      ...state.download,
      current: null,
      runBytes: event.run_bytes,
      lectures: state.download.lectures.map((lecture) =>
        lecture.status === "downloading" ? { ...lecture, status: "stopped" as const, speed: null } : lecture,
      ),
    };
    return { ...state, download, result: event, step: "done", view: "steps", online: true };
  }
  const download = state.download;
  if (!download) return state;
  switch (event.type) {
    case "lecture_started":
      return {
        ...state,
        download: {
          ...updateLecture(download, event.key, { status: "downloading", percent: null }),
          current: event.key,
        },
      };
    case "progress": {
      const next = updateLecture(download, event.key, { percent: event.percent, speed: event.speed });
      return { ...state, download: { ...next, runBytes: event.run_bytes } };
    }
    case "lecture_finished": {
      const status = STATUS[event.result];
      const next = updateLecture(download, event.key, {
        status,
        reason: event.reason,
        percent: status === "done" ? 100 : null,
        speed: null,
      });
      return { ...state, download: { ...next, current: next.current === event.key ? null : next.current } };
    }
    case "run_error":
      return { ...state, download: { ...download, error: event.error, current: null } };
    case "paused":
      return { ...state, download: { ...download, paused: event.paused } };
  }
}

export function reduce(state: State, action: Action): State {
  switch (action.type) {
    case "loaded":
      return { ...state, app: action.app, settings: action.app.settings };
    case "settings":
      return { ...state, settings: action.settings };
    case "view":
      return { ...state, view: action.view };
    case "step":
      return { ...state, step: action.step, view: "steps" };
    case "signed_in":
      return { ...state, signedInAs: action.name };
    case "course":
      return { ...state, course: action.course };
    case "started":
      return {
        ...state,
        step: "download",
        view: "steps",
        result: null,
        download: {
          lectures: action.lectures.map((lecture) => ({
            ...lecture,
            status: "waiting",
            reason: null,
            percent: null,
            speed: null,
          })),
          folder: action.folder,
          current: null,
          runBytes: 0,
          paused: false,
          error: null,
          startedAt: action.at,
        },
      };
    case "events":
      return action.events.reduce(applyEvent, state);
    case "update":
      return { ...state, update: action.update };
    case "close_asked":
      return { ...state, closeAsked: action.asked };
  }
}
