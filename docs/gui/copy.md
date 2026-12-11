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
| sign_in.portal_label | Organization portal | | Optional Udemy Business subdomain. |
| sign_in.portal_help | Leave as www for standard udemy.com, or enter your company subdomain. | | |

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
| course.chapter_selected | {selected} of {total} | | When only some lectures in a chapter are ticked. |
| course.lecture_protected | Protected | | Badge on a protected lecture inside a chapter. |
| course.protected_note | {count} lectures are protected and can't be saved. They'll be skipped. | | Only when the course has some. |
| course.protected_note_one | 1 lecture is protected and can't be saved. It'll be skipped. | | When it has one. |
| course.save_label | What to save | | |
| course.save_videos | Videos | | |
| course.save_captions | Captions | | |
| course.captions_language | Caption language | | |
| course.captions_all | All available | | Download every caption language offered. |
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
| course.estimated_size | About {size} needed | | Estimated download size for the selected lectures. |
| course.more_options | More options | B | Disclosure. |
| course.h265 | Smaller files (H.265) | | |
| course.h265_help | Takes longer. Windows' own player may need the free HEVC Video Extensions from the Microsoft Store. VLC plays them without it. | | |
| course.parallel_label | Downloads at the same time | | |
| course.parallel_help | More is faster on a fast connection. | | |
| course.numbering | Number lectures across chapters | | |
| course.download | Download | B | The main action. |
| course.nothing_selected | Choose at least one lecture. | | Inline, below the chapter list, when none is ticked. |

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
| download.status_captions | Saving captions... | | While captions are downloading after the video. |
| download.status_files | Saving files... | | While course files are downloading after the video. |
| download.status_encoding | Making video smaller... | | While re-encoding to H.265. |
| download.status_done | Done | | |
| download.status_already | Already saved | | |
| download.status_protected | Protected, can't be saved | | |
| download.status_failed | Failed | | Followed by the reason from errors.md. |
| download.status_stopped | Stopped | | The lecture that was running when Cancel was pressed. |
| download.notices_title | Background activity | | Shown when retries or warnings happen during a download. |
| download.notices_logs | Open log folder | B | |
| download.pause | Pause | B | |
| download.resume | Resume | B | Replaces Pause while paused. |
| download.cancel | Cancel | B | |
| download.cancel_all | Stop all | B | Stops the active download and clears queued courses. |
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
| dialog.sign_out_title | Sign out? | | |
| dialog.sign_out_body | The app forgets your saved sign in and which browser it came from. Your saved courses stay where they are. | | |
| dialog.sign_out_confirm | Sign out | B | |
| dialog.sign_out_keep | Stay signed in | B | Default button. |
| dialog.power_title | Downloads finished | | |
| dialog.power_sleep | Your computer will go to sleep in {seconds} seconds. | | |
| dialog.power_shutdown | Your computer will shut down in {seconds} seconds. | | |

## Banners and notices

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| banner.offline | No internet connection. Downloads will continue when you're back online. | | Across the top of the window. |
| banner.update | A new version is available. | | Phase 4. |
| banner.update_get | Get it | B | Opens the releases page. |
| banner.update_install | Install update | B | Downloads and runs the verified installer. |
| banner.update_downloading | Downloading update... | | Shown while fetching the installer. |

## Settings

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| settings.title | Settings | | |
| settings.subtitle | Changes apply right away and are saved automatically. | | |
| settings.theme | Theme | | |
| settings.theme_system | Same as Windows | | |
| settings.theme_light | Light | | |
| settings.theme_dark | Dark | | |
| settings.folder | Default folder | | |
| settings.quality | Default video quality | | |
| settings.reset | Reset to defaults | B | |
| settings.close | Back | B | Same intent as nav.back: settings save as they change. |
| settings.section_signin | Sign in | | |
| settings.section_signin_desc | Connect your browser or a saved session file so the app can look up your courses. | | |
| settings.section_saving | Saving | | |
| settings.section_saving_desc | Choose where courses go and what extra material gets saved alongside videos. | | |
| settings.section_video | Video and speed | | |
| settings.section_video_desc | Balance file size, picture quality, and download speed. | | |
| settings.section_appearance | Appearance | | |
| settings.section_appearance_desc | Match your system look or pick light or dark mode. | | |
| settings.section_library | Library and backup | | |
| settings.section_library_desc | Scan extra folders for offline courses or export a backup of your progress and notes. | | |
| settings.keep_vtt | Keep original VTT | | |
| settings.keep_vtt_help | Keep original subtitle files alongside converted SRT captions. | | |
| settings.id_folder | Use course ID | | |
| settings.id_folder_help | Name the course folder after its numeric ID instead of its title. | | |
| settings.encoder_label | Video encoder | | |
| settings.encoder_auto | Automatic | | |
| settings.encoder_cpu | Software (CPU) | | |
| settings.encoder_nvenc | NVIDIA (NVENC) | | |
| settings.encoder_qsv | Intel (Quick Sync) | | |
| settings.encoder_amf | AMD (AMF) | | |
| settings.crf_label | Compression level | | |
| settings.crf_help | Lower means sharper picture and larger files (18 to 35). | | |
| settings.preset_label | Encoding speed | | |
| settings.parallel_lectures | Lectures at once | | |
| settings.parallel_lectures_help | Download multiple lectures simultaneously (1 to 4). | | |
| settings.speed_limit | Speed limit | | |
| settings.speed_unlimited | Unlimited | | |
| settings.post_action | When queue finishes | | |
| settings.post_none | Do nothing | | |
| settings.post_notify | Show notification | | |
| settings.post_sleep | Sleep computer | | |
| settings.post_shutdown | Shut down computer | | |
| settings.add_folder | Add folder | B | |
| settings.export_backup | Export backup | B | |
| settings.backup_done | Backup saved | | |
| settings.test_signin | Test sign in | B | |

## Navigation and Dashboard

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| nav.courses | Courses | B | Sidebar tab. |
| nav.library | Library | B | Sidebar tab. |
| nav.activity | Activity log | B | Sidebar footer tab. |
| dash.title | Your courses | | |
| dash.subtitle | Paste a Udemy course link to inspect its chapters and save it offline. | | |
| dash.paste_placeholder | Paste a Udemy course link... | | |
| dash.lookup | Look up | B | |
| dash.browse_enrolled | My courses | B | Opens enrolled courses picker. |
| dash.sign_out | Sign out | B | Forgets the saved sign in, then shows Sign in. |
| dash.signed_in_as | Signed in as {name} | | Account line in the dashboard header. |
| dash.batch_import | Batch add | B | Opens multi-URL import dialog. |
| dash.enrolled_title | Your Udemy courses | | |
| dash.enrolled_subtitle | Choose courses from your account to add to your dashboard. | | |
| dash.enrolled_search | Search your courses... | | |
| dash.enrolled_add | Add selected | B | |
| dash.enrolled_download | Download selected | B | |
| dash.enrolled_empty | No courses found in your account. | | |
| dash.enrolled_loading | Loading your Udemy courses... | | |
| dash.batch_title | Add multiple courses | | |
| dash.batch_placeholder | Paste one Udemy course link per line... | | |
| dash.batch_add | Add courses | B | |
| dash.stat_courses | Courses | | |
| dash.stat_downloading | Downloading | | |
| dash.stat_finished | Finished | | |
| dash.stat_lectures | Lectures saved | | |
| dash.search_placeholder | Search courses... | | |
| dash.filter_all | All | B | |
| dash.filter_downloading | Downloading | B | |
| dash.filter_finished | Finished | B | |
| dash.filter_failed | Failed | B | |
| dash.sort_newest | Newest first | | |
| dash.sort_oldest | Oldest first | | |
| dash.sort_title | Title A to Z | | |
| dash.status_ready | Ready | | |
| dash.status_queued | Queued | | |
| dash.status_downloading | Downloading | | |
| dash.status_finished | Finished | | |
| dash.status_stopped | Stopped | | |
| dash.status_failed | Needs attention | | |
| dash.chapters | Chapters | B | |
| dash.download_all | Download all | B | |
| dash.check_updates | Check updates | B | |
| dash.up_to_date | Up to date | | |
| dash.new_lectures | {count} new lectures | | |
| dash.download_new | Download new | B | |
| dash.watch | Watch | B | |
| dash.details | View progress | B | |
| dash.remove | Remove | B | |
| dash.clear_history | Clear finished | B | |
| dash.clear_confirm_title | Clear finished courses? | | |
| dash.clear_confirm_body | This removes finished, stopped, and failed entries from your list. Downloaded files stay on disk. | | |
| dash.clear_confirm | Clear list | B | |
| dash.move_up | Move up | B | |
| dash.move_down | Move down | B | |
| dash.empty_title | No courses yet | | |
| dash.empty_body | Paste a Udemy course link above to preview chapters and start saving lectures offline. | | |
| dash.queued_notice | Added to the download queue. It will start automatically next. | | |
| dash.back_courses | Back to courses | B | |

## Library and Player

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| library.title | Library | | |
| library.subtitle | Watch your saved courses offline right inside the app. | | |
| library.search_placeholder | Search library... | | |
| library.refresh | Refresh | B | |
| library.filter_all | All | B | |
| library.filter_in_progress | In progress | B | |
| library.filter_unwatched | Not started | B | |
| library.filter_completed | Completed | B | |
| library.sort_recent | Recently watched | | |
| library.sort_size | Largest first | | |
| library.sort_progress | Most watched | | |
| library.sort_title | Title A to Z | | |
| library.transcript_hits | Matches inside transcripts | | |
| library.delete_files | Delete files | B | |
| library.delete_title | Delete downloaded files? | | |
| library.delete_body | This permanently deletes the video files for {title} from your computer. Your notes and progress stay saved. | | |
| library.delete_confirm | Delete files | B | |
| library.continue | Continue watching | | |
| library.no_matches | No courses match your search or filter. | | |
| library.resume | Resume | B | |
| library.watched_progress | {watched} of {total} watched | | |
| library.empty_title | Your library is empty | | |
| library.empty_body | Download a course from the Courses tab and it will appear here ready to watch offline. | | |
| library.go_courses | Go to courses | B | |
| player.back | Back to library | B | |
| player.lectures | Lectures | | |
| player.tab_lectures | Lectures | B | |
| player.tab_transcript | Transcript | B | |
| player.tab_notes | Notes | B | |
| player.mark_watched | Mark watched | B | |
| player.watched | Watched | B | |
| player.previous | Previous | B | |
| player.next | Next | B | |
| player.autoplay | Autoplay | B | |
| player.up_next | Up next in {seconds}s | | |
| player.play_now | Play now | B | |
| player.pip | Mini player | B | |
| player.theatre | Theatre mode | B | |
| player.open_external | External player | B | |
| player.codec_error | This video couldn't play inside the app. Open it in your computer's media player instead. | | |
| player.transcript_empty | No captions available for this lecture. | | |
| player.transcript_search | Search transcript... | | |
| player.notes_placeholder | Add a timestamped note (Enter to save)... | | |
| player.notes_save | Save note | B | |
| player.notes_export | Export notes | B | |
| player.notes_empty | No notes for this lecture yet. | | |
| player.resources | Course files | | |
| player.loop_set_a | Set loop | B | |
| player.loop_set_b | End loop | B | |
| player.loop_clear | Clear loop | B | |
| player.captions_off | Captions off | | |
| player.play | Play | B | Icon button in the control bar. |
| player.pause | Pause | B | Icon button in the control bar. |
| player.back_10 | Back 10 seconds | B | Icon button in the control bar. |
| player.forward_10 | Forward 10 seconds | B | Icon button in the control bar. |
| player.seek | Position in the video | | Accessible name of the seek bar. |
| player.volume | Volume | | Accessible name of the volume slider. |
| player.mute | Mute | B | Icon button in the control bar. |
| player.unmute | Unmute | B | Icon button in the control bar. |
| player.captions | Captions | B | Icon button that turns captions on and off. |
| player.fullscreen | Full screen | B | Icon button in the control bar. |
| player.exit_fullscreen | Exit full screen | B | Icon button in the control bar. |
| player.loading | Loading video... | | |
| player.shortcuts | Space play/pause, arrows seek, F fullscreen, B note, N next | | |

## Command Palette

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| palette.trigger | Quick search | B | Sidebar shortcut button. |
| palette.placeholder | Jump to a course, tab, or action... | | |
| palette.empty | No matching commands or courses. | | |
| shortcuts.title | Keyboard shortcuts | | Cheat sheet modal title. |
| shortcuts.trigger | Shortcuts | B | Command palette & footer trigger. |

## Activity Log

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| activity.title | Activity log | | |
| activity.subtitle | Live events, retries, and errors from background downloads. | | |
| activity.filter_all | All | B | |
| activity.filter_warnings | Warnings | B | |
| activity.filter_errors | Errors | B | |
| activity.search_placeholder | Filter log messages... | | |
| activity.copy | Copy logs | B | |
| activity.clear | Clear | B | |
| activity.empty | No log entries match this filter yet. | | |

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
| about.check_updates | Check for updates | B | |
| about.checking | Checking for updates... | | Live region while the check runs. |
| about.up_to_date | You have the latest version. | | |
| about.update_available | Version {version} is available. | | |
| about.update_notes | Release notes | B | Opens the release page. |
| about.check_failed | The app couldn't check for updates. Check your connection, then try again. | | |

## Welcome (first run)

Shown once, before Sign in, the first time the app opens. Each row names a program or need, from the bridge
(`check_prerequisites`), with a link to get it when it's missing.

| Key | Text | Kind | Notes |
| --- | ---- | ---- | ----- |
| welcome.title | Before you start | | |
| welcome.intro | The app checks that this computer has what it needs to save and play your courses. | | |
| welcome.checking | Checking this computer... | | Live region while the check runs. |
| welcome.ready | Everything is ready. | | |
| welcome.missing | Some things are missing. Install them from the links, then press Check again. | | |
| welcome.found | Ready | | Badge on a row that passed. |
| welcome.not_found | Missing | | Badge on a required row that failed. |
| welcome.low | Low | | Badge on a recommended row that failed. |
| welcome.get | Get it | B | Opens where to download the missing item. |
| welcome.website | Website | B | Opens where to download an item that was found, to update or reinstall it. |
| welcome.recheck | Check again | B | |
| welcome.continue | Continue | B | Goes to Sign in. |
| welcome.skip | Continue anyway | B | Shown when something required is missing. |
