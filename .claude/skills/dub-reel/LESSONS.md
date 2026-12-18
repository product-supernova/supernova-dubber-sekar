# Lessons from earlier dubs

Each point comes from a real problem. Read before translating and again before reporting "done".

## Writing the translation
- Write to be said, not read: everyday spoken register, contractions and fillers ("Ugh, this traffic").
- Put English loanwords and brand names in the target script. Brand spellings that worked:
  hi/mr सुपरफ्लो, ta சூப்பர்ஃப்ளோ, kn ಸೂಪರ್ಫ್ಲೋ, ml സൂപ്പർഫ്ലോ, bn সুপারফ্লো. Never split a brand or button name.
- Keep in Latin letters only English that the source speaker deliberately says in English.
- The voice reads everything aloud: no style instructions, no [tags], no notes in the text.
- "I said it in Hindi" becomes the dub's language. "The owner doesn't know Hindi" also changes to the dub's language.
  The app UI on screen may still show the source language: tell the user.
- A message the speaker dictates in the source language is dubbed into the target language.
- Name food and objects by what the viewer sees (for example the right kind of onion or banana).
- Follow the source's call to action exactly ("install button below" and "button in the description" differ).
- If a transcribed word makes no sense, check the on-screen text. If a very short opening is heard two ways,
  ask the user: a native ear beats the transcriber.

## Wording that was heard wrong (avoid or check)
| Language | Problem | What worked |
|---|---|---|
| Hindi | "तुमने ही रखे हैं" / "दोस्त ने ही रखे" heard as the opposite ("नहीं") | drop the bare "ही": "…का ही काम है" |
| Hindi | "अब से" heard as "आपसे"; "भेज" (send) heard as "बेच" (sell) | check these words by repeat |
| Tamil | "வேலை வெட்டி இல்லையா" heard as "did you quit your job?" | "உனக்கு வேற வேலையே இல்லையா?" |
| Tamil | "Install Now" heard as நோ or நவ் | ask the user to listen |
| Kannada | "ಡೆಲಿವರಿ ಮಾಡಿದ್ದೀರ" sounds like a question | "ಮಾಡಿಬಿಟ್ರಿ" |
| Kannada | "ಇಟ್ಟು ಹೋಗಿರ್ತಾನೆ" heard as "taken away" | "ಇಲ್ಲಿ ಇಟ್ಟಿರ್ತಾನೆ" |
| Malayalam | "ടേബിളിൽ" lost a syllable | "മേശപ്പുറത്ത്" |
| Marathi, Bengali | "friend kept it" heard as plural "friends" | reword, then recheck |
| English | "Want it too?" heard as "Wanted to?" | "If you want it too, …" |

In app lists, check **every** name. Gmail in particular gets dropped.

## Checking
- One transcript of a long file can silently skip the start or mis-hear word endings. Check short spans.
- One odd reading is not a defect. The same reading in every pass and every take means: rewrite the line.
- A span that starts mid-word can invent a word. A high score can still hide one wrong word.
- Nobody has checked pronunciation by ear. Say so and name the lines a native speaker should hear.

## Timing
- Shorten a line rather than speed it up. Above about 5% speed-up, verbs start to be heard differently.
- Fast speakers: shorten the opening lines early (`dub.py lengths`).
- A line recorded on its own comes out slower than inside the full script.
- Changing wording changes the length of the recording: check timing again.

## Batches of reels
- Reels made in one batch often share a voiceover (same script, different opening shots). Compare the
  `work/orig_voice.wav` files first. If they match, record once, copy `work/takes` and `work/select_*.json`
  to the other jobs, shift their line starts by the offset between the two voices, then only `mix`, `build`
  and `verify`. No new speech calls are made for unchanged lines.
- Check the download number on each original's end card against the CTA clips in `assets/cta`. If they
  differ, tell the user before delivering.

## Sound effects
- There is usually no effects file, so effects are separated from the video. Some come out weaker: say so.
- If the user supplies the real effects file, save it over `jobs/<job>/work/effects.wav` (48 kHz stereo WAV)
  after `prepare`, then `mix` and `build`.
- A music bed hides pauses, so confirm line starts by transcribing short pieces.

## Gemini service
- Empty replies or very slow calls happen when too much runs at once or the service is busy: run again.
  Do not record and run heavy checks at the same time.
- HTTP 403 "unregistered callers" means the key is empty. 400 or 401 means the key is wrong.
  Check by status only; never print the key.
- Do not send `system_instruction` to the speech model (HTTP 400).
- A speech reply can arrive with no audio in it; `gem.speak` retries, so only a repeated failure matters.

## Delivery notes
- Notion sub-items are linked through the "Related back to Task manager" relation; the title property's name is
  empty, so query in "rows" mode to see names.

## Taller than 9:16, 4K, and closing fades (W51 Hindi reels)
- Reels that are taller than 9:16 (for example 720x1608) now work: the card is scaled to the height and cropped at the sides.
- 4K reels (2160x3840) re-encode every frame. Set `"crf": 21` in `job.json` to keep each file near 60 MB
  (the default 16 gives files as big as the source). Keep about 15 GB of disk free.
- Some reels end with a one-frame fade to black on the last frame; end-card detection now treats it as part of the card.
  If a build prints a file as big as the source and no "end card reads" line, detection found no end card: check this first.
- Set `"first_line_earliest"` in `job.json` to the real first start; the default 0.25 s moves a later first line to 0.25 s.
- Real line starts come from the pause list that `prepare` prints (pauses of 1.5 s or more split lines), not from the
  transcript's timestamps. Check the speaker with a pitch check before choosing male or female: the transcriber's
  M/F label was wrong for one reel.
- The original end cards of older reels show 4.6/5 and 1 Cr+ downloads; the CTA clips show 4.7/5 and 10L+.
  Tell the user before delivering.
- If `voices` stops with a network error (URLError), run it again; finished languages are kept.

## Done before (videos are not in this repo)
Telugu-source reels into Hindi, Tamil, Kannada and Malayalam (bus delay, food delivery, hostel, petrol, traffic,
onions); Rain delay into Marathi and Bengali; a W48 Marathi/Bengali set; W48 Telugu "Lift tomato" and
"Tomato on scooty" (12 videos); W48 "Sandeep V9" five reels (30 videos, delivered to Drive and Notion);
W49 Hostel food Upma, Hindi to Tamil.
W51 Hindi WhatsApp/Instagram chat reels (7) into Marathi and Bengali (14 videos).
