# YouDemall Offline: copy document

Every string the app shows, in English. The frontend (Phase 2B) takes its text from here, and the key in the first
column is the id it uses. `{name}` is filled in by the app.

Written to the copy rules in [`../GUI_PLAN.md`](../GUI_PLAN.md#copy-rules):

- Plain words. "Protected" instead of DRM, "video quality" instead of HLS or resolution, "sign in" instead of
  cookies or tokens. The only exception is the cookies file option, which is for people who already know what one is.
- Every error says what happened and what to do next. Errors have their own page:
  [`errors.md`](errors.md).
- Button labels are 1 to 3 words. One label per intent: the main action is always "Download".
- No em-dashes or en-dashes.

`tests/test_gui_copy.py` checks these rules for every row marked as a button (**B**) and for all text, so the
document can't drift from them.

## Window and steps

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| app.name | YouDemall Offline | | Window title and About. |
| app.disclaimer | YouDemall Offline isn't made by or connected with Udemy. | | About screen and installer. |
| steps.label | Steps | | Accessible name of the step indicator. |
| steps.sign_in | Sign in | | |
| steps.course | Course | | |
| steps.download | Download | | |
| steps.done | Done | | |
| steps.current | Step {number} of 4: {name} | | Screen readers only. |
| nav.back | Back | B | |
| nav.settings | Settings | B | Icon button with this tooltip. |
| nav.about | About | B | Inside Settings. |

## 1. Sign in

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| sign_in.title | Sign in | | |
| sign_in.intro | The app uses the browser you're already signed into Udemy with. It never sees your password. | | |
| sign_in.browser_label | Which browser are you signed into Udemy with? | | |
| sign_in.recommended | Recommended | | Badge next to Firefox. |
| sign_in.not_found | Not found on this computer | | Shown greyed out next to browsers that aren't installed. |
| sign_in.check | Check | B | |
| sign_in.checking | Checking your sign in... | | Live region while the check runs. |
| sign_in.signed_in_as | Signed in as {name} | | Success line. |
| sign_in.continue | Continue | B | Goes to the Course step. |
| sign_in.other_ways | Other options | B | Disclosure under the browser choice. |
| sign_in.cookies_file_label | Cookies file | | Inside "Other options". |
| sign_in.cookies_file_help | A cookies.txt file exported from your browser with a cookies extension. | | |
| sign_in.cookies_file_choose | Choose file | B | |
| sign_in.empty | Choose your browser, then press Check. | | Empty state. |

## 2. Course

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| course.title | Course | | |
| course.link_label | Course link | | Label above the field. |
| course.link_help | Copy it from your browser's address bar. | | Helper text below the label. |
| course.empty | Paste a course link to see its chapters. | | Empty state. |
| course.loading | Looking up the course... | | Live region while the skeleton shows. |
| course.summary | {chapters} chapters, {lectures} lectures | | Under the course title. |
| course.chapters_label | Chapters | | |
| course.select_all | Select all | B | |
| course.select_none | Select none | B | |
| course.chapter_row | {number}. {title} | | |
| course.chapter_lectures | {count} lectures | | |
| course.chapter_lectures_one | 1 lecture | | When a chapter has one. |
| course.protected_note | {count} lectures are protected and can't be saved. They'll be skipped. | | Only when the course has some. |
| course.protected_note_one | 1 lecture is protected and can't be saved. It'll be skipped. | | When it has one. |
| course.save_label | What to save | | |
| course.save_videos | Videos | | |
| course.save_captions | Captions | | |
| course.captions_language | Caption language | | |
| course.save_files | Course files | | Downloadable files and articles. |
| course.save_quizzes | Quizzes and exercises | | |
| course.quality_label | Video quality | | |
| course.quality_best | Best available | | |
| course.quality_1080 | 1080p | | |
| course.quality_720 | 720p | | |
| course.quality_480 | 480p (smaller files) | | |
| course.folder_label | Save to | | |
| course.folder_change | Change | B | Opens the folder picker. |
| course.folder_free | {size} free on this drive | | |
| course.more_options | More options | B | Disclosure. |
| course.h265 | Smaller files (H.265) | | |
| course.h265_help | Takes longer. Windows' own player may need the free HEVC Video Extensions from the Microsoft Store. VLC plays them without it. | | |
| course.parallel_label | Downloads at the same time | | |
| course.parallel_help | More is faster on a fast connection. | | |
| course.numbering | Number lectures across chapters | | |
| course.download | Download | B | The main action. |
| course.nothing_selected | Choose at least one chapter. | | Inline, below the chapter list, when none is ticked. |

## 3. Download

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| download.title | Downloading | | |
| download.paused_title | Paused | | |
| download.overall | {done} of {total} lectures | | |
| download.size | {size} saved | | |
| download.time_left | About {time} left | | Only once there is enough to estimate it. |
| download.speed | {speed}/s | | Mono. |
| download.status_waiting | Waiting | | |
| download.status_downloading | Downloading | | |
| download.status_done | Done | | |
| download.status_already | Already saved | | |
| download.status_protected | Protected, can't be saved | | |
| download.status_failed | Failed | | Followed by the reason from errors.md. |
| download.status_stopped | Stopped | | The lecture that was running when Cancel was pressed. |
| download.pause | Pause | B | |
| download.resume | Resume | B | Replaces Pause while paused. |
| download.cancel | Cancel | B | |
| download.pausing | Pausing after this file... | | Live region. |
| download.awake | Your computer will stay awake until the download finishes. | | Small note under the buttons. |
| download.announce | {done} of {total} lectures saved | | Polite live region, every 10 lectures or 30 seconds. |

## 4. Done

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| done.title | Done | | |
| done.title_stopped | Download stopped | | When the run was cancelled. |
| done.stopped_help | Everything that finished is saved. Download the course again to continue where it stopped. | | |
| done.saved | {count} saved | | |
| done.already | {count} already there | | |
| done.protected | {count} protected | | |
| done.failed | {count} failed | | |
| done.open_folder | Open folder | B | The main button. |
| done.retry | Retry failed | B | Only when something failed. |
| done.another | Save another course | B | |
| done.failed_label | These didn't save | | Heading of the failed list. |
| done.copy_details | Copy details | B | Copies the log file's path. |
| done.copied | Copied | | Short notice, disappears after 2 seconds. |

## Dialogs

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| dialog.cancel_title | Cancel the download? | | |
| dialog.cancel_body | Everything that finished stays saved. You can download the course again later to get the rest. | | |
| dialog.cancel_confirm | Cancel download | B | |
| dialog.cancel_keep | Keep downloading | B | Default button. |
| dialog.close_title | Close while downloading? | | |
| dialog.close_body | The download will stop. Everything that finished stays saved. | | |
| dialog.close_confirm | Close | B | |
| dialog.close_keep | Keep downloading | B | Default button. |
| dialog.many_title | This course has {lectures} lectures | | Before a large download. |
| dialog.many_body | It may take a long time and use a lot of space. | | |
| dialog.many_confirm | Download | B | |
| dialog.many_back | Back | B | |

## Banners and notices

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| banner.offline | No internet connection. Downloads will continue when you're back online. | | Across the top of the window. |
| banner.update | A new version is available. | | Phase 4. |
| banner.update_get | Get it | B | Opens the releases page. |

## Settings

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| settings.title | Settings | | |
| settings.theme | Theme | | |
| settings.theme_system | Same as Windows | | |
| settings.theme_light | Light | | |
| settings.theme_dark | Dark | | |
| settings.folder | Default folder | | |
| settings.quality | Default video quality | | |
| settings.reset | Reset to defaults | B | |
| settings.close | Back | B | Same intent as nav.back: settings save as they change. |

## About

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| about.title | About | | |
| about.version | Version {version} | | |
| about.tools_label | Programs included | | |
| about.tool_row | {name} {version}, {licence} licence | | One row each for FFmpeg, aria2 and yt-dlp. |
| about.tool_source | Source code | B | Link. |
| about.tool_licence | Licence text | B | Opens the licence shipped with the app. |
| about.logs | Open log folder | B | |
