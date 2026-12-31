<!-- A copy of docs/fission180/install.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Installing and updating Fission 180

All downloads are on the **[Releases page](https://github.com/Luca0422git/Fission-180/releases)**: take the newest release at the
top. (Fission 180's betas are "pre-releases" on GitHub. That is why GitHub's "latest" button does not show them.)

There is no account, no licence key and no sign-in.

## Which file to take

- **Windows 10 or 11:** the file that ends in `-installer.exe` (about 650 MB). It installs to `C:\Program Files\Fission180` and adds a
  Start menu entry and an uninstaller. A FreeCAD you already have is not touched.
- **Windows, without installing:** the file that ends in `.7z` (about 550 MB). Unpack it with [7-Zip](https://www.7-zip.org) anywhere, for
  example `C:\Fission180`, and run `bin\Fission180.exe`. Nothing is installed or registered.
- **Linux (64-bit Intel or AMD):** the file that ends in `.AppImage` (about 1 GB).
- **Meta Quest, Android phones and tablets:** the file that ends in `-Android-arm64.apk` (about 210 MB).

The zip with "quick update" in its name is for a Fission 180 you already have: [quick-update.md](quick-update.md).

## Windows

1. Download the installer and start it.
2. Windows may show a blue window, **Windows protected your PC**, because the installer is not signed with a paid certificate. Click **More
   info**, then **Run anyway**. [Why it appears, what to do when an antivirus program complains, and how to check that your download is the
   real one](smartscreen.md).
3. Start **Fission 180** from the Start menu.

## Linux

Make the AppImage executable and start it, with the name of the file you downloaded:

```
chmod +x Fission180_*.AppImage
./Fission180_*.AppImage
```

If your system has no FUSE, run it with `--appimage-extract` first and start `squashfs-root/AppRun`. Keep the AppImage in a folder of your
own, such as `~/Applications`, so that Fission 180 may replace it when it updates.

## Meta Quest

Everything happens in the headset. You need no PC and no cable.

1. Open the **browser** in the headset and go to the [Releases page](https://github.com/Luca0422git/Fission-180/releases).
2. Download the file that ends in `-Android-arm64.apk`.
3. Open the download. If the headset asks, allow the browser to install apps, then choose **Install**.
4. Start Fission 180 from your apps.

Android phones and tablets work the same way. A new version installs over the old one and keeps your designs.

What the app has: on the Quest design, animation, drawings, electronics and manufacture; on phones and tablets design, animation, drawings and
manufacture. Simulation, Generative Design, Render and DWG files are on the PC, and so is printing a drawing. A design that uses them still opens
in the app and keeps them.

Fission 180 on Windows can also show a design in a headset that is connected to the PC: [vr-view.md](vr-view.md).

## What your computer needs

- **Windows 10 or 11, 64-bit**, or **Linux on a 64-bit Intel or AMD processor**. There is **no macOS version**.
- A graphics card and driver with OpenGL 2.0 or newer. Any PC from roughly the last ten years with an up-to-date graphics driver should be
  fine. If the 3D view stays black, update the driver first.
- About **3 GB** of free disk space, plus room for your designs.
- For big simulations: memory. A very fine mesh can take several GB.

## Updating

Fission 180 looks for a new version when it starts, at most once a day (switch it off in **Preferences > General**, or check any time with
**Help > Check for Updates**). When there is one, an update icon appears at the top right of the window and a line at the top of Home, with
**What's new**, **Update now** and **Later**. Nothing is installed until you click **Update now**, and Fission 180 asks about unsaved designs
first.

- **Windows:** Update now does it all. Or download the newest installer and run it over the old one. Your settings are in
  `%APPDATA%\Fission180` and your designs where you saved them, not in the program's folder.
- **Linux:** Update now replaces the AppImage itself. The new one comes down next to it, is checked, takes its place under the same name when
  Fission 180 closes, and starts.
- **Quest and Android:** Update now has the browser download the new `.apk`. Open the download and it installs over the app.

Next to the downloads there is a file `SHA256SUMS.txt` with the fingerprint of each file: [how to check a download](smartscreen.md).

## Coming from SciForge

Fission 180 was called **SciForge** until November 2026, and releases up to 0.1.0-beta.3.2.1 still carry that name. Install Fission 180: it
replaces SciForge, and your designs, settings, places and AI keys come with it.
