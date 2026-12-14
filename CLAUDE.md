# Supernova dubber

For any dubbing request, use the `dub-reel` skill.

## Which computer am I on?
- Windows: run commands as `.\.venv\Scripts\python.exe scripts\dub.py ...`; setup is `setup/windows.ps1`.
- Mac: `./.venv/bin/python scripts/dub.py ...`; setup is `setup/mac.sh`.
The Python code is the same on both. Do not make separate copies of scripts per operating system or per batch.

## Rules that always apply
- Never commit, print or echo `.env` or any key.
- Never commit videos or audio.
- Voices are Gemini: male `Achird`, female `Despina` (see `config.json`). Do not use ElevenLabs.
- Translation is done by you in the session, not by a script or another API.
- Change only the human voice. Keep the sound effects and the picture; follow the original timing.
- Scripts must work on Windows and Mac: use `pathlib`, UTF-8, and the bundled FFmpeg. No shell-only steps.
- You cannot hear audio. Say that pronunciation needs a native speaker's ear.
