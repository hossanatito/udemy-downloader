// The contract between the page and the Python bridge (udemy_downloader/gui/bridge.py), documented in
// docs/gui/bridge.md. The mock bridge (mock.ts) follows it too.

export type Quality = "best" | "1080" | "720" | "480";
export type Theme = "system" | "light" | "dark";
export type H265Encoder = "auto" | "libx265" | "nvenc" | "qsv" | "amf";
export type H265Preset = "ultrafast" | "superfast" | "veryfast" | "faster" | "fast" | "medium" | "slow";
export type SpeedLimit = "unlimited" | "1M" | "2M" | "5M" | "10M" | "20M";
export type PostAction = "none" | "notify" | "sleep" | "shutdown";

export type Settings = {
  browser: string | null;
  cookies_file: string | null;
  portal?: string;
  folder: string;
  quality: Quality;
  caption_language: string | null;
  save_videos: boolean;
  save_captions: boolean;
  save_files: boolean;
  save_quizzes: boolean;
  h265: boolean;
  h265_encoder: H265Encoder;
  h265_crf: number;
  h265_preset: H265Preset;
  parallel: number;
  parallel_lectures: number;
  speed_limit?: SpeedLimit;
  post_download_action?: PostAction;
  min_free_mb?: number;
  numbering: boolean;
  keep_vtt: boolean;
  id_as_course_name: boolean;
  player_speed?: number;
  player_autoplay?: boolean;
  extra_library_folders?: string[];
  theme: Theme;
  onboarded?: boolean;
};

export type Browser = { id: string; name: string; installed: boolean; recommended: boolean };

export type CourseStatus = "ready" | "queued" | "downloading" | "finished" | "stopped" | "failed";

export type CourseHistory = {
  id: string;
  url: string;
  title: string;
  image: string | null;
  folder: string;
  status: CourseStatus;
  total_lectures: number;
  downloaded: number;
  already_present: number;
  protected: number;
  failed: number;
  run_bytes: number;
  added_at: number;
  updated_at: number;
  last_options?: DownloadOptions | null;
};

export type EnrolledCourse = {
  id: string;
  slug: string;
  title: string;
  url: string;
  image_url: string | null;
  instructor: string;
  completion_ratio: number;
  archived: boolean;
  source: string;
};

export type LibraryCaption = { lang: string; label: string; path: string };
export type LibraryResource = { name: string; path: string; ext: string; size_bytes: number };
export type LibraryLecture = {
  id: string;
  title: string;
  kind?: "video" | "article";
  path: string;
  size_bytes: number;
  captions: LibraryCaption[];
};
export type LibraryChapter = {
  index: number;
  title: string;
  lectures: LibraryLecture[];
  resources?: LibraryResource[];
};
export type LibraryCourse = {
  id: string;
  title: string;
  url: string;
  image: string | null;
  folder: string;
  chapters: LibraryChapter[];
  lecture_count: number;
  watched_count: number;
  total_bytes: number;
  last_lecture: string | null;
  last_watched_at: number;
  watched: string[];
  positions: Record<string, { position: number; duration: number }>;
  updated_at: number;
};

export type TranscriptCue = { start: number; end: number; text: string };
export type TranscriptHit = {
  course_id: string;
  course_title: string;
  lecture_id: string;
  lecture_title: string;
  chapter_title: string;
  timestamp: number;
  snippet: string;
  match_in: "title" | "transcript";
};
export type StudyNote = { id: string; timestamp: number; text: string; created_at: number };

export type WatchProgress = {
  last_lecture: string | null;
  last_watched_at: number;
  positions: Record<string, { position: number; duration: number }>;
  watched: string[];
};

export type LogEntry = {
  id: number;
  timestamp: string;
  level: string;
  logger: string;
  message: string;
};

export type AppState = {
  version: string;
  settings: Settings;
  browsers: Browser[];
  system_language: string;
  courses?: CourseHistory[];
};

// an id from docs/gui/errors.md, the values its text needs, and the technical details for "Copy details"
export type BridgeError = { id: string; params: Record<string, string>; details: string };
export type Reason = { id: string; params: Record<string, string> };

export type Failed = { ok: false; error: BridgeError };

export type CourseLecture = { key: string; title: string; kind: string; protected: boolean; duration?: number };
export type CourseChapter = { index: number; title: string; lectures: CourseLecture[] };
export type Course = {
  id?: string;
  title: string;
  url: string;
  image: string | null;
  chapters: CourseChapter[];
  lecture_count: number;
  protected_count: number;
  total_duration_seconds?: number;
  caption_languages: { code: string; label: string }[];
  default_caption_language: string | null;
};

export type CourseUpdateResult =
  | { ok: true; course_id: string; new_count: number; new_keys: string[]; total_lectures: number }
  | Failed;

export type DownloadOptions = {
  course_id?: string;
  chapters?: number[];
  lectures?: string[];
  folder: string;
  quality: Quality;
  caption_language: string | null;
  save_videos: boolean;
  save_captions: boolean;
  save_files: boolean;
  save_quizzes: boolean;
  h265: boolean;
  h265_encoder?: H265Encoder;
  h265_crf?: number;
  h265_preset?: H265Preset;
  parallel: number;
  parallel_lectures?: number;
  speed_limit?: SpeedLimit;
  numbering: boolean;
  keep_vtt?: boolean;
  id_as_course_name?: boolean;
};

export type PlannedLecture = { key: string; chapter: string; chapter_index: number; title: string; protected: boolean };

export type LectureResult = "downloaded" | "already_present" | "skipped" | "skipped_protected" | "failed" | "cancelled";

export type ActivityStep = "video" | "captions" | "files" | "encoding" | "warning";

export type StartDownloadResult =
  | { ok: true; queued?: boolean; course_id?: string; lectures: PlannedLecture[]; folder: string }
  | Failed;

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
  | {
      type: "activity";
      key: string | null;
      step: ActivityStep;
      message: string;
      level: "info" | "warning" | "error";
    }
  | { type: "lecture_finished"; key: string | null; result: LectureResult; reason: Reason | null }
  | {
      type: "run_finished";
      course_id?: string;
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
  | { type: "connection"; online: boolean }
  | { type: "courses_updated"; courses: CourseHistory[] }
  | { type: "queue_started"; course_id: string; title: string; lectures: PlannedLecture[]; folder: string }
  | { type: "post_action"; action: "sleep" | "shutdown" }
  | { type: "log"; entry: LogEntry };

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

export type Prerequisite = {
  id: string;
  name: string;
  ok: boolean;
  detail: string;
  required: boolean;
  url: string | null;
};

export type UpdateInfo = { version: string; url: string; installer_url?: string; checksums_url?: string };

// every method returns a promise: pywebview's js_api calls are asynchronous
export interface Bridge {
  get_state(): Promise<AppState>;
  list_browsers(): Promise<Browser[]>;
  save_settings(changes: Partial<Settings>): Promise<{ settings: Settings; rejected: string[] }>;
  reset_settings(): Promise<{ settings: Settings; rejected: string[] }>;
  choose_cookies_file(): Promise<string | null>;
  check_sign_in(
    browser: string,
    cookies_file?: string | null,
    portal?: string | null,
  ): Promise<{ ok: true; name: string } | Failed>;
  list_enrolled_courses?(refresh?: boolean): Promise<{ ok: true; courses: EnrolledCourse[] } | Failed>;
  load_course(url: string): Promise<{ ok: true; course: Course } | Failed>;
  get_course_details?(course_id: string): Promise<{ ok: true; course: Course } | Failed>;
  check_course_updates?(course_id: string): Promise<CourseUpdateResult>;
  choose_folder(): Promise<{ folder: string; free: number | null } | null>;
  free_space(folder: string): Promise<{ free: number | null }>;
  start_download(options: DownloadOptions): Promise<StartDownloadResult>;
  retry_failed(): Promise<StartDownloadResult>;
  pause(): Promise<void>;
  resume(): Promise<void>;
  cancel(): Promise<void>;
  cancel_all?(): Promise<{ ok: true; courses: CourseHistory[] }>;
  move_queued?(course_id: string, direction: "up" | "down"): Promise<{ ok: true; queue: string[] }>;
  is_downloading(): Promise<boolean>;
  open_folder(path?: string | null): Promise<void>;
  open_file?(path: string): Promise<{ ok: true } | Failed>;
  get_courses?(): Promise<CourseHistory[]>;
  remove_course?(course_id: string): Promise<{ ok: true; courses: CourseHistory[] }>;
  clear_history?(): Promise<{ ok: true; courses: CourseHistory[] }>;
  get_library?(): Promise<LibraryCourse[]>;
  save_watch_progress?(
    course_id: string,
    lecture_id: string,
    position: number,
    duration: number,
    watched?: boolean | null,
  ): Promise<{ ok: true; progress: WatchProgress }>;
  get_media_url?(path: string): Promise<{ ok: true; url: string } | Failed>;
  get_transcript?(path: string): Promise<{ ok: true; cues: TranscriptCue[] } | Failed>;
  search_transcripts?(query: string): Promise<TranscriptHit[]>;
  get_notes?(course_id: string): Promise<Record<string, StudyNote[]>>;
  add_note?(
    course_id: string,
    lecture_id: string,
    timestamp: number,
    text: string,
  ): Promise<{ ok: true; note: StudyNote; notes: Record<string, StudyNote[]> } | Failed>;
  delete_note?(
    course_id: string,
    lecture_id: string,
    note_id: string,
  ): Promise<{ ok: true; notes: Record<string, StudyNote[]> }>;
  export_notes?(course_id: string, course_title?: string): Promise<{ ok: true; markdown: string }>;
  delete_course_files?(
    course_id: string,
  ): Promise<{ ok: true; library: LibraryCourse[]; courses: CourseHistory[] } | Failed>;
  add_library_folder?(): Promise<{ settings: Settings; library: LibraryCourse[] } | null>;
  remove_library_folder?(folder: string): Promise<{ settings: Settings; library: LibraryCourse[] }>;
  export_backup?(): Promise<{ ok: true; path: string } | Failed>;
  get_logs?(): Promise<LogEntry[]>;
  clear_logs?(): Promise<void>;
  copy_logs?(): Promise<{ text: string }>;
  about(): Promise<About>;
  open_licence(file_name: string): Promise<void>;
  open_url(url: string): Promise<void>;
  open_log_folder(): Promise<void>;
  copy_details(): Promise<{ text: string }>;
  check_update?(): Promise<UpdateInfo | null>;
  check_update_now?(): Promise<{ ok: true; current: string; update: UpdateInfo | null } | Failed>;
  sign_out?(): Promise<{ ok: true; settings: Settings } | Failed>;
  check_prerequisites?(): Promise<{ ready: boolean; items: Prerequisite[] }>;
  install_update?(
    installer_url?: string | null,
    checksums_url?: string | null,
    fallback_url?: string | null,
  ): Promise<{ ok: true; launched: boolean; path?: string } | Failed>;
  run_post_action?(action: "sleep" | "shutdown"): Promise<{ ok: boolean }>;
  close_window?(): Promise<void>;
}
