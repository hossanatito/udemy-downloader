# YouDemall Offline: Help

YouDemall Offline saves Udemy courses you are enrolled in so you can watch them offline on Windows 10 and 11 (64-bit).
YouDemall Offline isn't made by or connected with Udemy.

---

## 1. Installing on Windows

Download `YouDemall-Offline-<version>-win64-setup.exe` from the
[Releases page](https://github.com/hossanatito/udemy-downloader/releases/latest) and run it. It installs into your
own user folder, so you do **not** need an administrator password.

Because the installer is currently unsigned, Windows may show a blue *"Windows protected your PC"* warning the
first time you run it. Click **More info**, then **Run anyway**. See the
[Windows SmartScreen guide](smartscreen.md) for step-by-step instructions.

---

## 2. Signing in

YouDemall Offline never asks for your Udemy password. Instead, it uses the browser you are already signed in to
Udemy with.

1. Open **Firefox** (recommended), go to Udemy, and sign in to your account.
2. Open YouDemall Offline, choose **Firefox**, and press **Check**.
3. When you see *"Signed in as ..."*, press **Continue**. Your choice is remembered for next time.

**Why Firefox is recommended:** Newer versions of Google Chrome and Microsoft Edge lock their sign-in data on
Windows so other apps cannot read it. If YouDemall Offline says it couldn't read your sign-in from Chrome or Edge,
either sign in with Firefox or use **Other options → Cookies file** to pick an exported `cookies.txt` file from
a browser extension.

---

## 3. Choosing video quality

On the **Course** step, paste the course link from your browser's address bar (it starts with `udemy.com/course/`).
Once the chapters load, pick what you want to save and choose a **Video quality**:

| Quality | When to choose it |
| ------- | ----------------- |
| **Best available** | Sharpest picture, largest files. Good default if you have plenty of space. |
| **1080p** | Full HD. Looks crisp on laptops and desktop monitors. |
| **720p** | Good balance of clarity and file size for laptops or tablets. |
| **480p (smaller files)** | Smallest downloads. Useful on slow connections or low disk space. |

Under **More options**, you can also turn on **Smaller files (H.265)**. This re-encodes videos to take less space,
using your graphics card when available. It takes longer, and Windows' built-in player may ask for the free
*HEVC Video Extensions* add-on from the Microsoft Store (VLC plays the files without it).

---

## 4. What "Protected, can't be saved" means

Some Udemy lectures use copy protection. YouDemall Offline cannot save protected lectures — it marks them as
**Protected, can't be saved** and skips them automatically while saving the rest of the course (unprotected videos,
captions, downloadable files, articles, quizzes, and exercises).

---

## 5. Where your files go

- **Course files:** By default, courses are saved in your **Videos** folder (or **Downloads** if you don't have a
  Videos folder). You can change the folder on the **Course** step or set a new default under **Settings** (the
  gear icon at the top right).
- **Resuming later:** If you press **Cancel**, lose internet, or close the app mid-download, everything that
  finished stays saved. Download the same course to the same folder later and YouDemall Offline will skip what is
  already saved and download the rest.
- **Settings and logs:** Your settings live in `%APPDATA%\YouDemall Offline` and log files live in
  `%LOCALAPPDATA%\YouDemall Offline\logs`. To find the logs quickly, open **Settings → About → Open log folder**,
  or press **Copy details** on the **Done** screen when reporting a problem.

---

## 6. If something didn't save

- Press **Retry failed** on the **Done** screen to try only the lectures that failed.
- If Udemy says it isn't answering right now, wait a few minutes and press **Try again**.
- If a problem keeps happening, press **Copy details** on the **Done** screen and include the log file when asking
  for help.
