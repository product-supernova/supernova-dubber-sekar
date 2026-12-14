"""Gemini calls: speech and listening. The key goes in a header, never in the address or on screen."""
import base64, io, json, time, urllib.error, urllib.request, wave
import numpy as np
from .common import CONFIG, LANGS, SR, env

def _post(model, body, timeout=280, tries=6):
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
    key = env('GEMINI_API_KEY', required=True)
    data = json.dumps(body).encode('utf-8'); last = ''
    for a in range(tries):
        req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code} {e.reason}'
            if e.code in (400, 401, 403, 404): break       # retrying cannot fix these
        except Exception as e:
            last = type(e).__name__
        time.sleep(6*(a+1))
    raise RuntimeError(f'Gemini {model} failed: {last}')

def speak(text, lang, voice):
    """One take, 24 kHz mono. Do not put style instructions in the text: the model reads them aloud."""
    body = {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "languageCode": LANGS[lang]['locale'], "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    for a in range(5):                             # the service sometimes answers without audio when busy
        d = _post(CONFIG['models']['speech'], body)
        try:
            pcm = base64.b64decode(d['candidates'][0]['content']['parts'][0]['inlineData']['data'])
            return np.frombuffer(pcm, np.int16).astype(np.float32)
        except (KeyError, IndexError):
            time.sleep(5*(a+1))
    raise RuntimeError(f'Gemini returned no audio 5 times ({lang}, voice {voice}). Run the command again later.')

def ask(prompt, seg, sr=SR):
    pad = np.zeros(sr//2, np.float32); bio = io.BytesIO()
    with wave.open(bio, 'wb') as o:
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr)
        o.writeframes(np.clip(np.concatenate([pad, seg, pad]), -32767, 32767).astype(np.int16).tobytes())
    body = {"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(bio.getvalue()).decode()}}]}]}
    for a in range(4):
        d = _post(CONFIG['models']['check'], body, timeout=240)
        try:
            out = d['candidates'][0]['content']['parts'][0]['text'].strip()
            if not out.lower().startswith('thought'): return out
        except (KeyError, IndexError):
            time.sleep(4*(a+1))
    return '(no response)'

def heard(lang, seg):
    """Word-for-word transcript of a short piece of audio, in the language's own script."""
    name = LANGS[lang]['name']
    prompt = (f'Transcribe this {name} audio VERBATIM exactly as spoken, in native script. Pay close attention '
              'to every word and its ending. Do not correct anything. Output only the transcript.')
    for attempt in range(3):
        extra = f' Write every {name} word in {name} script, never in Latin letters.' if attempt else ''
        text = ' '.join(ask(prompt + extra, seg).split())
        letters = [c for c in text if c.isalpha()]
        if sum(c.isascii() for c in letters) <= 0.5*len(letters): break      # not romanised
    return text
