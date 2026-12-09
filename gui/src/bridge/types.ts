// The contract between the page and the Python bridge (udemy_downloader/gui/bridge.py), documented in
// docs/gui/bridge.md. The mock bridge (mock.ts) follows it too.

export type Quality = "best" | "1080" | "720" | "480";
export type Theme = "system" | "light" | "dark";

export type Settings = {
  browser: string | null;
  cookies_file: string | null;
  folder: string;
  quality: Quality;
  caption_language: string | null;
  save_videos: boolean;
  save_captions: boolean;
  save_files: boolean;
  save_quizzes: boolean;
  h265: boolean;
  parallel: number;
  numbering: boolean;
  theme: Theme;
};

export type Browser = { id: string; name: string; installed: boolean; recommended: boolean };

export type AppState = { version: string; settings: Settings; browsers: Browser[]; system_language: string };

// an id from docs/gui/errors.md, the values its text needs, and the technical details for "Copy details"
export type BridgeError = { id: string; params: Record<string, string>; details: string };
export type Reason = { id: string; params: Record<string, string> };

export type Failed = { ok: false; error: BridgeError };

export type CourseLecture = { key: string; title: string; kind: string; protected: boolean };
export type CourseChapter = { index: number; title: string; lectures: CourseLecture[] };
export type Course = {
  title: string;
  url: string;
  image: string | null;
  chapters: CourseChapter[];
  lecture_count: number;
  protected_count: number;
  caption_languages: { code: string; label: string }[];
  default_caption_language: string | null;
};

export type DownloadOptions = {
  chapters: number[];
  folder: string;
  quality: Quality;
  caption_language: string | null;
  save_videos: boolean;
  save_captions: boolean;
  save_files: boolean;
  save_quizzes: boolean;
  h265: boolean;
  parallel: number;
  numbering: boolean;
};

export type PlannedLecture = { key: string; chapter: string; chapter_index: number; title: string; protected: boolean };

export type LectureResult = "downloaded" | "already_present" | "skipped" | "skipped_protected" | "failed" | "cancelled";

export type BridgeEvent =
  | { type: "lecture_started"; key: string; title: string }
  | {
      type: "progress";
      key: string | null;
      label: string;
      percent: number | null;
      downloaded_bytes: number | null;
      total_bytes: number | null;
      speed: number | null;
      eta: number | null;
      run_bytes: number;
    }
  | { type: "lecture_finished"; key: string | null; result: LectureResult; reason: Reason | null }
  | {
      type: "run_finished";
      downloaded: number;
      already_present: number;
      protected: number;
      failed: { key: string | null; title: string; reason: Reason | null }[];
      cancelled: boolean;
      folder: string;
      run_bytes: number;
    }
  | { type: "run_error"; error: BridgeError }
  | { type: "paused"; paused: boolean }
  | { type: "connection"; online: boolean };

export type About = {
  version: string;
  log_folder: string;
  tools: {
    name: string;
    version: string;
    licence: string;
    homepage: string;
    source: string;
    licence_files: string[];
  }[];
};

export type UpdateInfo = { version: string; url: string };

// every method returns a promise: pywebview's js_api calls are asynchronous
export interface Bridge {
  get_state(): Promise<AppState>;
  list_browsers(): Promise<Browser[]>;
  save_settings(changes: Partial<Settings>): Promise<{ settings: Settings; rejected: string[] }>;
  reset_settings(): Promise<{ settings: Settings; rejected: string[] }>;
  choose_cookies_file(): Promise<string | null>;
  check_sign_in(browser: string, cookies_file?: string | null): Promise<{ ok: true; name: string } | Failed>;
  load_course(url: string): Promise<{ ok: true; course: Course } | Failed>;
  choose_folder(): Promise<{ folder: string; free: number | null } | null>;
  free_space(folder: string): Promise<{ free: number | null }>;
  start_download(options: DownloadOptions): Promise<{ ok: true; lectures: PlannedLecture[]; folder: string } | Failed>;
  retry_failed(): Promise<{ ok: true; lectures: PlannedLecture[]; folder: string } | Failed>;
  pause(): Promise<void>;
  resume(): Promise<void>;
  cancel(): Promise<void>;
  is_downloading(): Promise<boolean>;
  open_folder(path?: string | null): Promise<void>;
  about(): Promise<About>;
  open_licence(file_name: string): Promise<void>;
  open_url(url: string): Promise<void>;
  open_log_folder(): Promise<void>;
  copy_details(): Promise<{ text: string }>;
  check_update?(): Promise<UpdateInfo | null>;
  close_window?(): Promise<void>;
}
