# Test Fixtures

Saved API responses and sample files used by the test suite.

| File | Used by | Origin |
| ---- | ------- | ------ |
| `curriculum.json` | `test_parser.py`, `test_course_data.py`, `test_run.py`, `test_file_output.py`, `test_udemy.py` | **Hand-made** in the shape of a `subscriber-curriculum-items` response, with every page combined |
| `course_info.json` | `test_api.py`, `test_udemy.py` | **Hand-made** in the shape of a `subscribed-courses` search |
| `quizzes.json` | `test_api.py`, `test_writers.py`, `test_run.py`, `test_file_output.py` | **Hand-made**: three `quizzes/{id}/assessments` responses (a quiz, a coding assignment, an empty one) |
| `practice.json` | `test_api.py`, `test_writers.py`, `test_file_output.py` | **Hand-made**: a practice with its components, its questions and a download link |
| `mpd_formats.json` | `test_parser.py` and every test that parses a DRM lecture | **Hand-made**: the format list yt-dlp returns for a DASH manifest |
| `hls_master.m3u8`, `hls_variant.m3u8` | `test_parser.py` and every test that parses an HLS lecture | **Hand-made** playlists |
| `sample_captions.vtt` | `test_vtt_to_srt.py` | Hand-written sample (millisecond timings, HTML entities, multi-line cues, non-ASCII text) |
| `role_play_page.html` | `test_role_play.py`, `test_api.py`, `test_file_output.py` | **Hand-made** to mimic the Next.js flight format that `extract_role_play` parses |

**None of the API responses was captured from Udemy.** They were written by hand, with the field names and the
nesting that the code reads, so they prove that the parser handles the shapes *as the code expects them*. If a
download ever breaks on something the tests pass, compare the saved response with a real one and fix whichever of
the two is wrong.

Before committing a new fixture here, strip all sensitive fields (bearer tokens, session cookies,
`media_license_token`, account emails, and personal info). The hand-made fixtures follow the same rule: every
token is a placeholder starting with `FAKE_`, every id is made up, and every url points at `example.invalid`,
which cannot resolve.

## The example course

`curriculum.json` describes one small course that the other fixtures belong to: id `900001`, slug
`example-course`, on the `www` portal. Its first chapter holds a plain video (three mp4 sources, an HLS playlist,
captions in two languages and three supplementary assets), an e-book and an article; its second one a DRM video, a
video without captions, a quiz, a practice and a role play. `helpers.py` names its ids and its chapter folders.

A chapter is numbered by its place among all the course's items, which is why the second chapter is `05`.

## How the tests use the fixtures

- `conftest.py` answers every request the program makes for the example course from these files, through a
  `FakeSession` with a table of urls.
- A test that needs a response the files don't have copies the fixture and changes the one field it is about
  (for example, blanks a label), so that each edge case sits next to the test that needs it.
- Two guards keep a test from doing more than it means to: a request that reaches the network, or a start of
  `aria2c`, `ffmpeg` or `yt-dlp`, fails the test. The few tests that want the real tools are marked
  `real_tools` and are skipped where the tool isn't installed.

`role_play_page.html` only proves the parser handles the format as the code expects it. If the
download of role plays ever breaks, replace it with a saved, anonymised copy of a real role play
page and fix the parser against that.
