# supernova-dubber-sekar

Dubs short Supernova / Superflow reels on your own computer (Windows or Mac), driven by Claude Code.
The human voice is replaced, the sound effects and picture are kept, and the end card is swapped to the new language.

## What runs where
| On your computer | Online (needs internet) |
|---|---|
| Video and audio processing, voice/effects separation | Claude Code (translation and decisions) |
| All files and finished videos | Gemini speech and transcription (your API key) |
| | Notion, Drive, Slack (only if you ask for delivery) |

## Setup (once)
1. Install Git, **Python 3.11** and [Claude Code](https://claude.com/claude-code). Sign in with your own account.
2. Get the code: `git clone https://github.com/product-supernova/supernova-dubber-sekar.git`
3. Open the folder and run the setup:
   - Windows (PowerShell): `powershell -ExecutionPolicy Bypass -File setup\windows.ps1`
   - Mac: `sh setup/mac.sh`
4. Open the `.env` file and paste your `GEMINI_API_KEY`. Get it through a password manager, never Slack or chat.
5. Run the setup again, or `python scripts/dub.py check`, until it says `Ready.`

The first run also downloads the separation model. End cards (about 830 MB in total) are downloaded by the setup.

## Use
Open a terminal in this folder, start `claude`, and say for example:

> Dub C:\Users\me\Downloads\reel.mp4 (Hindi) into Tamil.

The skill in `.claude/skills/dub-reel` tells Claude the steps and rules.

## Sharing changes
Before you start: `git pull`. After you change scripts or rules: commit and push.

**Never commit** `.env`, videos or audio. `.gitignore` already blocks them; do not force-add.

## Status
Built from a workflow used on a Mac. **Not yet tested on Windows**, and these rewritten scripts have not yet
dubbed a full video end to end. Nobody has checked pronunciation by ear automatically: a native speaker should listen.
