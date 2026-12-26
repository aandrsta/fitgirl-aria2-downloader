# requirements

## what you need

- **Windows** with [Python 3.13 or newer](https://www.python.org/downloads/windows/). make sure `python.exe` works in PowerShell. 
- **[aria2](https://github.com/aria2/aria2/releases)**. put `aria2c.exe` one folder above `run.cmd`. 
- **Chrome** with the [extension](./extension/) enabled. the script opens links in your default browser, so use the same browser profile you installed it in.
- **enough disk space** for the files you picked. the queue stops starting new downloads when your storage is less than 2 GiB. leave extra room if you're unpacking the archives too.

## where your links go

paste all the links for one game into [links.txt](./links.txt) and save it. open [run.cmd](./run.cmd) and hit Enter to start or resume. the downloader only reads links from this file.

hit `2` to edit `links.txt` in Notepad. if you've replaced the list and want to go back to an older game, hit `3` to open your saved lists. copy the one you want into `links.txt`, save it and hit Enter at the main menu.

## where your files go

when you see `Download path`, type a full path like `E:\Games`. the script adds the game folder for you, so Battlefield Hardline goes in `E:\Games\Battlefield Hardline`.

each game remembers its own path. press Enter at the path prompt to keep it. switching folders leaves your old files where they are.

## folder layout

```text
aria2/
├── aria2c.exe
└── fitgirl-aria2-downloader/
    ├── run.cmd
    ├── main.py
    ├── downloader.py
    ├── links.txt
    ├── lists/
    └── extension/
        ├── manifest.json
        ├── content.js
        └── service-worker.js
```
## chrome setup

1. open `chrome://extensions/` and turn on **Developer mode**.
2. click **Load unpacked** and pick the `extension` folder next to `run.cmd`.
3. keep that folder in place. leave Chrome and the terminal open while downloading.

## quick check

open PowerShell in the `fitgirl-aria2-downloader` folder and run these after saving your links.

```powershell
python.exe --version
..\aria2c.exe --version
```

[back to the readme](./README.md)
