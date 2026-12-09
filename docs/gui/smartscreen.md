# Installing YouDemall Offline on Windows (SmartScreen guide)

YouDemall Offline is currently shipped **unsigned** while we build an initial user base (code-signing certificates
cost several hundred dollars a year). Because the installer is unsigned, Windows Defender SmartScreen will show a
warning the first time you run it.

## Getting past the SmartScreen warning

1. Download `YouDemall-Offline-<version>-win64-setup.exe` from the
   [Releases page](https://github.com/hossanatito/udemy-downloader/releases/latest).
2. Double-click the downloaded installer. Windows will show a blue dialog titled **"Windows protected your PC"**
   saying *"Microsoft Defender SmartScreen prevented an unrecognized app from starting"*.
3. Click **More info** (just below the first paragraph).
4. The publisher will show as *Unknown publisher*. Click **Run anyway** at the bottom.
5. Follow the short installer wizard. It installs into your own user folder (`%LOCALAPPDATA%\Programs\YouDemall Offline`),
   so it does **not** ask for an administrator password.

*(Screenshots of steps 2–4 will be added here in Phase 5 after testing on a real Windows 11 PC.)*

## Checking the download (optional)

Every release includes a `SHA256SUMS.txt` file. If you want to verify that the file wasn't corrupted or altered
in transit, open PowerShell in your Downloads folder and run:

```powershell
Get-FileHash .\YouDemall-Offline-*-win64-setup.exe -Algorithm SHA256
```

Compare the printed hash with the matching line in `SHA256SUMS.txt` from the release page.
