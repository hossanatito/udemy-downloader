# YouDemall Offline: error catalogue

Each error the app can show: what the user reads, what they can do about it, and where it comes from in the code.
The bridge (Phase 2A) turns each exception into one of these ids, and the page shows the text for that id. The text
follows the copy rules in [`copy.md`](copy.md); `tests/test_gui_copy.py` checks this page too.

Every message is two parts: **what happened** and **what to do next**. Where an error belongs to a field or a step,
it is shown inline below it, with the action as a button. Nothing here is a pop-up.

## Errors that stop a step

| Id | Where | What happened | What to do next | Button | Comes from |
| -- | ----- | ------------- | --------------- | ------ | ---------- |
| signed_out | Sign in | You're not signed in to Udemy in {browser}. | Open {browser}, sign in to Udemy, then press Check again. | Check again | `NotSignedIn` from `check_sign_in()` |
| sign_in_expired | Course, Download | Your Udemy sign in has expired. | Sign in to Udemy in {browser} again, then press Try again. | Try again | `NotSignedIn` after the Sign in step passed |
| browser_unreadable | Sign in | The app couldn't read your sign in from {browser}. Newer versions of Chrome and Edge lock it. | Sign in with Firefox instead, or use a cookies file under Other options. | Use Firefox | `CookiesUnreadable` from `update_auth()` |
| cookies_file_unreadable | Sign in | That cookies file couldn't be read. | Export it from your browser again and choose the new file. | Choose file | `CookiesUnreadable` with `browser="file"` |
| not_a_course_link | Course | That isn't a link to a Udemy course. | Open the course in your browser and copy the link from the address bar. It starts with udemy.com/course/. | | `InvalidCourseUrl`, also checked in the page as the link is typed |
| not_enrolled | Course | This course isn't in your Udemy account. | Check that you signed in with the account that has the course, then try again. | Try again | `CourseNotFound` |
| blocked | Any | Udemy isn't answering right now. It may be limiting how often it can be asked. | Wait a few minutes, then try again. | Try again | `BlockedByUdemy` |
| offline | Any | No internet connection. | Check your connection. Downloads will continue when you're back online. | Try again | `NetworkError`; also the offline banner |
| disk_full | Course, Download | There isn't enough space left on {drive}. | Free up space or choose another folder. | Change folder | Writing a file failed with "no space left" (`OSError` ENOSPC) |
| folder_not_writable | Course | The app can't save files in this folder. | Choose another folder, for example your Videos folder. | Change folder | `SetupError` for the output path, `PermissionError` |
| app_damaged | Any | Part of the app is missing or damaged. | Reinstall YouDemall Offline from the download page. | | `SetupError` from `pre_check()` (ffmpeg, aria2c or yt-dlp missing or too old) |
| sign_out_busy | Course | Downloads are still running. | Wait for them to finish, or cancel them, then sign out. | | `sign_out()` while a download runs or waits |
| unexpected | Any | Something went wrong. | Try again. If it happens again, press Copy details and include them in a bug report. | Try again | Any other exception; the log file has the details |

## Reasons a single lecture didn't save

Shown next to the lecture in the Download list and in the Done step's failed list. They don't stop the download.

| Id | Text | Comes from |
| -- | ---- | ---------- |
| protected | Protected, can't be saved | `LectureFinished.result == "skipped_protected"` |
| video_missing | This lecture has no video to save. | Lecture without sources ("Missing sources" in the log) |
| download_failed | Couldn't download it. Press Retry failed to try again. | A failed aria2c or yt-dlp run |
| caption_failed | The video saved, but its captions didn't. Press Retry failed to try again. | `problems` entry with `(caption: <language>)` |
| file_failed | The video saved, but {file} didn't. Press Retry failed to try again. | `problems` entry with `(asset: <file>)` or `(practice asset: <file>)` |
| page_failed | This page couldn't be saved. Press Retry failed to try again. | `problems` entry with `(quiz)`, `(practice)` or `(role-play)` |
| lecture_unexpected | Something went wrong with this lecture. Press Copy details to report it. | `problems` entry with `(unexpected error)` |
| encode_failed | Saved at its original size. Making it smaller didn't work. | H.265 encoding failed; the original is kept, so this is a note, not a failure |

## Not errors

These end a step on purpose and are shown as normal states, not in red.

| Case | Shown as | Comes from |
| ---- | -------- | ---------- |
| Cancelled by the user | Done step titled "Download stopped" (`done.title_stopped`) | `Cancelled`, `RunFinished.cancelled` |
| Nothing new to save | Every lecture "Already saved" | `LectureFinished.result == "already_present"` |

## Never shown in the app

The command line keeps these. They can't happen in the app, because it has no screen for them.

| Exception | Why not |
| --------- | ------- |
| `KeyfileError` | Keys and device files are for protected lectures, which the app doesn't save. |
| `ConfirmationUnavailable` | The app answers questions with a dialog, never on a terminal. |
