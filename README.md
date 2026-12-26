# FitGirl Repack Auto Downloader for FuckingFast

first time here? check the [requirements and setup](./REQUIREMENTS.md).

## grab a game

1. pick a game on [FitGirl Repacks](https://fitgirl-repacks.site/), open the **FuckingFast** links and click **Raw Text**.
2. paste the full list into [links.txt](./links.txt) and save it. **one game at a time.** keep the filenames after the `#`.
3. open [run.cmd](./run.cmd) and hit Enter to read `links.txt`. need to edit it first? hit `2` to open it in Notepad.
4. keep the suggested game folder name or type your own. if you see multiple packs, type `1,3` for the first and third or `all` for everything listed. double-check the language packs.
5. at `Download path`, hit Enter to keep the path shown or type a full path like `E:\Games`. the script adds the game folder for you.
6. check `Saving to`, then hit Enter for 3 parts at once or type `1` or `2`. hit `T` to test a link without downloading or `S` to save the list for later.
7. leave Chrome and the terminal open. finish any verification prompts in Chrome.

the downloader supports RAR, ZIP, 7z, split archives and BIN files. it skips soundtrack packs. check the last part number yourself since the script can only spot gaps.

## pick up where you left off

**still using the same `links.txt`?** open `run.cmd` and hit Enter. keep the same game folder and download path so the script can find your files.

**switched games?** hit `3` to open your [saved lists](./lists/). copy the contents of the game's `.txt` file back into `links.txt`, save it and hit `1` in the main menu.

finished files get skipped. **keep the `.partial` and `.aria2` files** so aria2c can resume if the server supports it.

## stuck?

- `[QUEUED]` means the local port is busy. leave the window open and the queue will start when the port frees up.
- `[NOT CONNECTED]`? check that the extension is on and refresh the file tab. the MHW extension still works. if you switch to the [bundled extension](./extension/), [set it up here](./REQUIREMENTS.md#chrome-setup) and keep only one enabled.
- if a part fails twice, check `failures.log` in the game's folder. hit `4` in the main menu to open the last download location.
- to check `links.txt` offline, run `python main.py --check` from this folder.
