# Folder Locker

Folder Locker is a Windows desktop application designed to protect private folders through password-based security, folder hiding, and folder locking features.

## Features

* Password-protected access
* Hide folders
* Unhide folders
* Lock folders
* Unlock folders
* Activity logging
* Backup and recovery
* Database integrity verification
* Modern graphical user interface
* Custom application icon
* Windows installer support

## Installation

### Option 1 - Installer (Recommended)

1. Go to the Releases page.
2. Download the latest Folder Locker installer.
3. Run the installer.
4. Complete the installation wizard.
5. Launch Folder Locker from the Start Menu or Windows Search.

### Option 2 - Run from Source

Install dependencies:

pip install -r requirements.txt

Run:

python folder_locker_webview.py

It serves `ui/index.html` locally through PyWebView and calls the backend through `bridge/api.py`. Folder lock/unlock, locked-mode folder registration, database restore, integrity recovery, and interrupted-operation resume/dismiss are implemented in Phase B.

### Debug Mode

For development and debugging, you can enable the browser developer tools by setting the `FOLDER_LOCKER_DEBUG` environment variable:

Windows Command Prompt:
```
set FOLDER_LOCKER_DEBUG=1
python folder_locker_webview.py
```

Windows PowerShell:
```
$env:FOLDER_LOCKER_DEBUG="1"
python folder_locker_webview.py
```

When debug mode is enabled, the developer tools window will open automatically, allowing you to inspect the DOM, debug JavaScript, and view console output. This is disabled by default for release builds.

The previous PySide6 and Qt entry points were removed in the repository cleanup; they remain available in `..\Folder Locker v9.0.0_BACKUP_before_cleanup.zip`.

Run the headless bridge tests with a redirected local app-data directory:

pip install -r requirements-dev.txt
pytest

The UI assets are static. Tailwind CSS is generated at development time; regenerate it with:

`%TEMP%\fl-tailwind\tailwindcss.exe -i ui/css/tailwind-input.css -o ui/css/tailwind.css --content "ui/index.html,ui/js/*.js" --minify`

(or install Tailwind CSS CLI v3.4.x and run the same command).

## Windows Defender SmartScreen

Because Folder Locker is an independent application and is not digitally signed, Windows may display:

"Windows protected your PC"

To continue:

1. Click "More info"
2. Click "Run anyway"

This warning is normal for newly released independent applications.

## Requirements

* Windows 10 or Windows 11
* Python 3.12 or later (for source version)

## Data Storage

Folder Locker stores user data inside:

%LOCALAPPDATA%\FolderLocker

This includes:

* Database files
* Configuration files
* Security signatures
* Activity logs

## License

This project is licensed under the MIT License.

## Author

Arnav

## Project Status

Folder Locker v9.0.0 is the current release of the project.
