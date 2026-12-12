# YouDemall Offline: the bridge between the page and Python

The window shows a React page (`gui/`). Everything it does on the computer goes through one Python object,
`Bridge` in [`udemy_downloader/gui/bridge.py`](../../udemy_downloader/gui/bridge.py), which pywebview hands to the
page as `window.pywebview.api`. This page is the contract between the two. The TypeScript side of it is
[`gui/src/bridge/types.ts`](../../gui/src/bridge/types.ts), and the mock bridge the screens are built against,
[`gui/src/bridge/mock.ts`](../../gui/src/bridge/mock.ts), follows it too.

## How the two talk

- **Page to Python:** the page calls a method on `window.pywebview.api`. Every call returns a promise, even where
  Python returns at once. The page waits for pywebview's `pywebviewready` event before the first call.
- **Python to page:** Python calls `window.__youdemall.receive(events)` with a list of events (below). Events are
  batched, at most about ten batches a second, and a newer progress event for the same file replaces an older one
  in the same batch.
- **Closing mid-download:** when the window is closed while a download runs, Python calls
  `window.__youdemall.confirmClose()` instead of closing. The page asks "Close while downloading?" and calls
  `close_window()` if the person agrees.
- **Errors:** a method that can fail returns `{ok: false, error}` instead of raising. `error` is
  `{id, params, details}`: `id` is a row of [`errors.md`](errors.md), `params` fills its `{placeholders}`, and
  `details` is the technical text that "Copy details" is for. The page never shows `details`.

## Methods

| Method | Returns | Notes |
| ------ | ------- | ----- |
| `get_state()` | `{version, settings, browsers, system_language}` | Called once at start. |
| `list_browsers()` | `[{id, name, installed, recommended}]` | Firefox first and recommended. |
| `save_settings(changes)` | `{settings, rejected}` | Saves at once; `rejected` lists keys with values it didn't accept. |
| `reset_settings()` | `{settings, rejected}` | Keeps the browser and cookies file. |
| `choose_cookies_file()` | path or `null` | The file dialog. |
| `check_sign_in(browser, cookies_file?)` | `{ok: true, name}` or failure | `browser` is a browser id, or `"file"` with `cookies_file`. Remembers the browser that worked. |
| `sign_out()` | `{ok: true, settings}` or failure `sign_out_busy` | Forgets the sign in: the session and its cookies in memory, the app's own `cookies.txt` copy, and the browser or cookies file in settings. The browser itself is untouched. Refused while a download runs or waits. |
| `load_course(url)` | `{ok: true, course}` or failure | Needs a sign in first. |
| `choose_folder()` | `{folder, free}` or `null` | `null` when the dialog is cancelled. |
| `free_space(folder)` | `{free}` | Bytes free on the folder's drive, or `null`. |
| `start_download(options)` | `{ok: true, lectures, folder}` or failure | `lectures` is the plan, in order; `folder` is the course's own folder. Remembers the options. |
| `retry_failed()` | as `start_download` | Runs the last download again; saved files are skipped, so only what failed is fetched. |
| `pause()`, `resume()` | nothing | Pausing takes effect before the next file. |
| `cancel()` | nothing | The run ends with `run_finished` and `cancelled: true`. |
| `is_downloading()` | boolean | |
| `open_folder(path?)` | nothing | The course folder after a download, else the default folder. |
| `about()` | `{version, log_folder, tools}` | `tools`: `[{name, version, licence, homepage, source, licence_files}]`. |
| `open_licence(file_name)` | nothing | Only files in the app's `licences` folder. |
| `open_url(url)` | nothing | Only `https://` addresses. |
| `open_log_folder()` | nothing | |
| `copy_details()` | `{text}` | Copies the app version and the log file's path. |
| `check_update()` | `{version, url}` or `null` | Checks GitHub Releases once for a newer version (never installs automatically). |
| `check_update_now()` | `{ok: true, current, update}` or failure | The About screen's Check for updates. `update` is `{version, url, installer_url?, checksums_url?}` or `null`; unlike `check_update()`, a failed check is reported instead of read as "no update". |
| `check_prerequisites()` | `{ready, items: [{id, name, ok, detail, required, url}]}` | The first-run Welcome screen: Python, FFmpeg, aria2, yt-dlp, a supported browser, the connection to Udemy and free disk space, each with where to get it. `ready` is true when every required item is found. Finishing the screen saves `onboarded: true` in settings. |
| `close_window()` | nothing | Only in the app (not the mock): stops any download and closes. |

### Shapes

- **settings**: `browser`, `cookies_file`, `folder`, `quality` (`best`, `1080`, `720`, `480`),
  `caption_language`, `save_videos`, `save_captions`, `save_files`, `save_quizzes`, `h265`, `parallel` (1 to 10),
  `numbering`, `theme` (`system`, `light`, `dark`).
- **course**: `title`, `url`, `image` (a `data:` URI of the course cover image, or `null` if unavailable),
  `lecture_count`, `protected_count`, `caption_languages` (`[{code, label}]`),
  `default_caption_language`, and `chapters`: `[{index, title, lectures: [{key, title, kind, protected}]}]`.
  A chapter's `index` is the parser's `chapter_index`, which also counts the lectures before it: it is an id,
  not the chapter's number. The page numbers chapters by their position.
- **options** for `start_download`: `chapters` (a list of chapter `index` values), optional `lectures` (a list of
  lecture keys to include), `folder`, `quality`, `caption_language`, `save_videos`, `save_captions`, `save_files`,
  `save_quizzes`, `h265`, `parallel`, `numbering`. An empty `chapters` or `lectures` fails with the id
  `nothing_selected` (shown as `course.nothing_selected`).
- **lecture key**: `"{chapter index}:{lecture index}"`. The plan, the course and every event use the same key.

## Events

| `type` | Fields | When |
| ------ | ------ | ---- |
| `lecture_started` | `key`, `title` | A lecture begins. |
| `progress` | `key`, `label` (the file), `percent`, `downloaded_bytes`, `total_bytes`, `speed` (bytes a second), `eta` (seconds), `run_bytes` | While a file downloads. Any of the numbers but `run_bytes` can be `null`. |
| `activity` | `key`, `step` (`video`, `captions`, `files`, `encoding`, `warning`), `message`, `level` (`info`, `warning`, `error`) | When a lecture moves to captions/files/encoding or a background retry/warning occurs. |
| `lecture_finished` | `key`, `result`, `reason` | `result` is `downloaded`, `already_present`, `skipped`, `skipped_protected`, `failed` or `cancelled`. `reason` is `{id, params}` from the second table of [`errors.md`](errors.md), or `null`. |
| `run_finished` | `downloaded`, `already_present`, `protected`, `failed` (`[{key, title, reason}]`), `cancelled`, `folder`, `run_bytes` | The run ended, whole or cancelled. The page moves to the Done step. |
| `run_error` | `error` | The run stopped on an error (same shape as a failure's `error`). |
| `paused` | `paused` | After `pause()` or `resume()`. |
| `connection` | `online` | The connection dropped or came back. While offline the run holds before its next file. |

## Trying the page without Python

`npm run dev` in `gui/` opens the page in a browser with the mock bridge. In the built page the mock is only used
with `?mock` in the address, so the app itself can never show made-up data. The mock's situations, picked with
`?scenario=`, are listed at the top of `mock.ts`; `?speed=` speeds it up and `?step=course|download|done` opens it
further in. `npm run screenshots` takes every step in both themes from the built page.
