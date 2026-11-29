# Browser voice facts: Web Speech and Kokoro

All sources read on 2026-11-20. Primary sources only, unless a row says "not confirmed".

## Summary

- **Browser speech works on iOS Safari and Android Chrome**, under different gesture rules. Chrome (desktop and Android, since 71) fires a `not-allowed` error if the page has never had a user activation. WebKit on iOS silently drops `speak()` unless the first call happens *inside* a user gesture handler; after that first call, later calls work. So the tap-to-wake handler must itself call `speechSynthesis.speak()` (and `AudioContext.resume()`).
- **Browser speech cannot be filtered.** The spec (Draft CG Report, 27 October 2026) defines no MediaStream, AudioNode or other output path. Asking for that output as a stream has been an open request for years.
- **Kokoro licences:** the model and the voice files sit in Apache-2.0 repositories, and no voice has its own licence. Caveats: the training data includes synthetic audio from closed TTS providers, with no per-voice provenance. Two non-English voices carry CC BY data. The Hugging Face repo has had no commit since 6 August 2025. The browser phonemiser uses eSpeak NG, which is GPL-3.0-or-later (whether it is bundled in compiled form is not confirmed).
- **Real download sizes:** 92.36 MB is the q8 file that the WASM path uses. The WebGPU path that the official demo uses is fp32, **325.5 MB**. Both need about 0.5 MB per voice, about 1.3 MB of phonemiser and 11 to 22 MB of ONNX Runtime WASM on top.
- **Kokoro on iOS Safari is not confirmed.** iOS 26 Safari ships WebGPU, but an open issue (#280, November 2025) reports that the official kokoro-js demo hangs on "Generating..." on iOS 26.1. No primary source publishes speed figures for any phone.
- **Caching:** transformers.js uses the Cache API by default (`transformers-cache`), and kokoro-js caches voices in Cache API `kokoro-voices`. In a Safari tab, script-writable storage, Cache API included, is deleted after 7 days of Safari use without the person interacting with the site. A one-time download is therefore not guaranteed on iPhone.

## 1. Web Speech API (speech synthesis) on phones

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Spec status | "Draft Community Group Report, 27 October 2026" (WebAudio CG); `SpeechSynthesis` "is the scripted web API for controlling a text-to-speech output" | https://webaudio.github.io/web-speech-api/ | 2026-11-20 |
| MDN baseline | SpeechSynthesis is "Baseline: Widely available" (since September 2018) | https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis | 2026-11-20 |
| Support: Chrome Android | `speak`, `getVoices`, `voiceschanged` supported (mirrors Chrome 33). **Android WebView: not supported** (`false`) | https://raw.githubusercontent.com/mdn/browser-compat-data/main/api/SpeechSynthesis.json | 2026-11-20 |
| Support: iOS Safari | Supported (mirrors Safari 7). `voiceschanged` event only from Safari 16 | same BCD file | 2026-11-20 |
| Gesture rule: Chrome | "The speechSynthesis.speak() function now throws an error if the document has not received a user activation." Removed in Chrome 71, desktop and Android. In practice it is a `not-allowed` error event | https://developer.chrome.com/blog/chrome-71-deps-rems ; https://chromestatus.com/api/v0/features/5687444770914304 | 2026-11-20 |
| Gesture rule: Chrome, detail | The intent-to-remove thread says speech is allowed if the frame or an ancestor has *ever* had user activation (sticky, not transient) | https://groups.google.com/a/chromium.org/g/blink-dev/c/WsnBm53M4Pc | 2026-11-20 |
| Gesture rule: iOS WebKit | On iOS, if the document requires a gesture for audio, `RequireUserGestureForSpeechStart` is set. `speak()` clears it only when called while "processingUserGesture". Otherwise it **returns silently** (no error event). After one in-gesture call, the restriction is gone for that page | https://raw.githubusercontent.com/WebKit/WebKit/main/Source/WebCore/Modules/speech/SpeechSynthesis.cpp | 2026-11-20 |
| Gesture rule: spec | The spec has no gesture rule. Only the error code: "not-allowed: Synthesis was not allowed to start by the user agent or system in the current context." | https://webaudio.github.io/web-speech-api/ | 2026-11-20 |
| Web Audio is also gated | In Chrome, an AudioContext created before a gesture starts "suspended" and needs `resume()` after the gesture (since Chrome 71) | https://developer.chrome.com/blog/autoplay | 2026-11-20 |
| Voices load late | The spec says that if the voice list "is not yet known", `getVoices()` "must return a SpeechSynthesisVoiceList of length zero". `voiceschanged` fires when it changes | https://webaudio.github.io/web-speech-api/ | 2026-11-20 |
| Voice list and fingerprinting | Safari 26.0 blocks *known fingerprinting scripts* from reading the voice list (a first-party script is not affected) | https://webkit.org/blog/17333/webkit-features-in-safari-26-0/ | 2026-11-20 |
| Pause on Android | "In Android, `pause()` ends the current utterance. `pause()` behaves the same as `cancel()`." | https://raw.githubusercontent.com/mdn/browser-compat-data/main/api/SpeechSynthesis.json | 2026-11-20 |
| Long utterances | The spec has a `text-too-long` error but sets no length | https://webaudio.github.io/web-speech-api/ | 2026-11-20 |
| Long utterances, Chrome 15 s cut-off | **Not confirmed.** Only secondary sources (forums, caniuse-derived notes) describe Chromium bug 679437: Google network voices stop after about 15 s, mainly on desktop. The tracker page was not readable | https://github.com/phetsims/utterance-queue/issues/60 (secondary) | 2026-11-20 |
| iOS: events after cancel | WebKit bug 238189 (NEW, unresolved): utterances queued straight after `cancel()` get no start or end events (reported on macOS, iOS mentioned in the description) | https://bugs.webkit.org/show_bug.cgi?id=238189 | 2026-11-20 |
| iOS: ducking | WebKit bug 278598 (NEW, iOS 17): speech "has aggressive ducking", so other audio is lowered during speech and for about 1 s after | https://bugs.webkit.org/show_bug.cgi?id=278598 | 2026-11-20 |
| iOS: pauses media | WebKit bug 218815 "speechSynthesis.speak pauses video elements, mutes getUserMedia streams": RESOLVED FIXED, last modified 2026-11-17 (the shipping Safari version is not stated) | https://bugs.webkit.org/show_bug.cgi?id=218815 | 2026-11-20 |
| Safari 26 fix | Pending utterances now get an error event when synthesis is cancelled | https://webkit.org/blog/17333/webkit-features-in-safari-26-0/ | 2026-11-20 |

## 2. Routing browser speech through Web Audio

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Output path in the spec | None. `SpeechSynthesis` and `SpeechSynthesisUtterance` expose no MediaStream, AudioNode or track. "Audio output device" appears only in the `audio-busy` and `audio-hardware` error codes | https://webaudio.github.io/web-speech-api/ | 2026-11-20 |
| WebKit implementation | `SpeechSynthesis.cpp` hands utterances to `PlatformSpeechSynthesizer`. The page gets no audio stream back | https://raw.githubusercontent.com/WebKit/WebKit/main/Source/WebCore/Modules/speech/SpeechSynthesis.cpp | 2026-11-20 |
| Open request | The request for a stream of SpeechSynthesis output (WICG speech-api issue #69, a related media-capture issue) is unresolved | https://lists.w3.org/Archives/Public/public-webrtc-logs/2020Sep/0207.html | 2026-11-20 |
| Chrome MediaStreamTrack work | The "Add MediaStreamTrack support to the Web Speech API" intent covers **recognition input**, not synthesis output | https://groups.google.com/a/chromium.org/g/blink-dev/c/4ibjEVQ-i0s | 2026-11-20 |
| Conclusion | **Confirmed by the spec:** a BiquadFilter or any Web Audio node cannot be applied to browser speech. Only `pitch`, `rate`, `volume` and `voice` on the utterance can be changed | https://webaudio.github.io/web-speech-api/ | 2026-11-20 |

## 3. Kokoro licences

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Model licence | Apache-2.0 ("This is an Apache-licensed model") | https://huggingface.co/hexgrad/Kokoro-82M | 2026-11-20 |
| Version | v1.0, released 2025-01-27. 82 M parameters. 54 voices | https://huggingface.co/hexgrad/Kokoro-82M | 2026-11-20 |
| Training data | "exclusively on permissive/non-copyrighted audio data": public domain, Apache/MIT audio, **synthetic audio from closed TTS providers**. Two CC BY sources: Koniwa `tnc` (CC BY 3.0) and SIWIS (CC BY 4.0) | https://huggingface.co/hexgrad/Kokoro-82M | 2026-11-20 |
| Voice licences | VOICES.md has **no licence statement** of its own. The voice files are in the same Apache-2.0 repository. Only the CC BY column marks Japanese voices built on Koniwa texts (for example `jf_gongitsune`) and French `ff_siwis` (SIWIS dataset) | https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md | 2026-11-20 |
| English voices and grades | American English: `af_heart` A, `af_bella` A-, `af_nicole` B-, the rest C+ or below. British English: `bf_emma` B-, the rest C or below | https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md | 2026-11-20 |
| ONNX conversion licence | Apache-2.0 | https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX | 2026-11-20 |
| kokoro-js licence | Apache-2.0 (v1.2.1) | https://registry.npmjs.org/kokoro-js | 2026-11-20 |
| Per-voice provenance | Not published. Issue #376 (open, October 2026) asks for per-voice training sources and gets no maintainer answer. Issue #394 (open, November 2026) asks about commercial use of `bm_george` output, also with no maintainer answer | https://github.com/hexgrad/kokoro/issues/376 ; https://github.com/hexgrad/kokoro/issues/394 | 2026-11-20 |
| Maintenance | Latest commit on hexgrad/kokoro `main`: 2025-08-06. Latest kokoro-js: 1.2.1, published 2025-05-03 | https://github.com/hexgrad/kokoro/commits/main ; https://registry.npmjs.org/kokoro-js | 2026-11-20 |
| Phonemiser licence | kokoro-js depends on `phonemizer` ^1.2.1 (Apache-2.0, "text to phones converter using eSpeak NG"). eSpeak NG "is released under the GPL version 3 or later license". **Not confirmed** whether the 1.3 MB bundle contains compiled eSpeak NG: the worker holds a large gzip payload that was not decoded | https://raw.githubusercontent.com/xenova/phonemizer.js/main/package.json ; https://github.com/espeak-ng/espeak-ng ; https://raw.githubusercontent.com/xenova/phonemizer.js/main/src/espeakng.worker.js | 2026-11-20 |

## 4. Kokoro in the browser

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Libraries | `kokoro-js` 1.2.1 (in hexgrad/kokoro, folder `kokoro.js`), built on `@huggingface/transformers` ^3.5.1. Transformers.js can also load it directly through `pipeline('text-to-speech', 'onnx-community/Kokoro-82M-v1.0-ONNX')` | https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/package.json ; https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX | 2026-11-20 |
| Transformers.js current | The README shows `@huggingface/transformers@4.3.2`. kokoro-js is still pinned to the 3.x range | https://github.com/huggingface/transformers.js | 2026-11-20 |
| ONNX Runtime version | transformers.js 3.5.1 pins `onnxruntime-web` `1.22.0-dev.20250409-89f8206ba4` | https://raw.githubusercontent.com/huggingface/transformers.js/3.5.1/package.json | 2026-11-20 |
| dtype to file | q8 maps to `_quantized`, q4 to `_q4`, q4f16 to `_q4f16`, fp16 to `_fp16`, fp32 to the plain file | https://raw.githubusercontent.com/huggingface/transformers.js/3.5.1/src/utils/dtypes.js | 2026-11-20 |
| Size fp32 (`model.onnx`) | 325,532,232 bytes (325.5 MB) | https://huggingface.co/api/models/onnx-community/Kokoro-82M-v1.0-ONNX/tree/main/onnx | 2026-11-20 |
| Size fp16 | 163,234,740 bytes (163.2 MB) | same | 2026-11-20 |
| Size q8 (`model_quantized.onnx`) | 92,361,116 bytes (92.4 MB, 88.1 MiB). **This is the plan's 92 MB** | same | 2026-11-20 |
| Size q8f16 | 86,033,585 bytes (86.0 MB). The smallest file, but it has no dtype key in the transformers.js 3.5.1 mapping | same | 2026-11-20 |
| Size q4 | 305,215,966 bytes (305.2 MB). Larger than q8 | same | 2026-11-20 |
| Size q4f16 | 154,586,422 bytes (154.6 MB) | same | 2026-11-20 |
| Size uint8 / uint8f16 | 177,464,632 bytes / 114,209,226 bytes | same | 2026-11-20 |
| Voice file | About 522 KB each (`af_heart.bin` 522,240 bytes). Fetched from Hugging Face on first use | https://huggingface.co/api/models/onnx-community/Kokoro-82M-v1.0-ONNX/tree/main/voices | 2026-11-20 |
| Runtime WASM | `ort-wasm-simd-threaded.jsep.wasm` 21,872,216 bytes (the WebGPU-capable build). `ort-wasm-simd-threaded.wasm` 11,210,254 bytes (onnxruntime-web 1.22.0) | https://data.jsdelivr.com/v1/packages/npm/onnxruntime-web@1.22.0?structure=flat | 2026-11-20 |
| Phonemiser bundle | `dist/phonemizer.js` 1,322,380 bytes | https://data.jsdelivr.com/v1/packages/npm/phonemizer@1.2.1?structure=flat | 2026-11-20 |
| WebGPU against WASM | kokoro-js devices: `"wasm"` and `"webgpu"`. The README recommends fp32 with WebGPU. The official demo picks `webgpu` with **fp32** when WebGPU is detected, and otherwise `wasm` with **q8**. The library default dtype is fp32 | https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/README.md ; https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/demo/src/worker.js ; https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/src/kokoro.js | 2026-11-20 |
| Transformers.js defaults | "fp32" is the default for WebGPU and "q8" for WASM. The README says "The WebGPU API is still experimental in many browsers." | https://github.com/huggingface/transformers.js | 2026-11-20 |
| WebGPU: iOS Safari | Shipping in Safari 26.0 "for macOS, iOS, iPadOS, and visionOS" (15 September 2025) | https://webkit.org/blog/17333/webkit-features-in-safari-26-0/ | 2026-11-20 |
| WebGPU: Android Chrome | Chrome 121 and later, "devices running Android 12 and greater" with "Qualcomm and ARM GPUs" | https://developer.chrome.com/blog/new-in-webgpu-121 | 2026-11-20 |
| Kokoro on iOS Safari | **Not confirmed to work.** Issue #280 "Kokorojs not supported on IOS" (open, 21 November 2025): the official webml-community demo is stuck on "Generating..." on iOS 26.1. No replies | https://github.com/hexgrad/kokoro/issues/280 | 2026-11-20 |
| Kokoro on Android Chrome | No primary source confirms or denies it. Requirements are as for WebGPU above, otherwise WASM | n/a | 2026-11-20 |
| Speed figures | **None published by a primary source for any device.** The kokoro-js README and the model card give no figures. The author's launch post (16 January 2025) gives only sizes. Secondary benchmark pages exist but name no reproducible method, so they are not used here | https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/README.md ; https://huggingface.co/posts/Xenova/503648859052804 | 2026-11-20 |
| Streaming | `TextSplitterStream` plus `tts.stream(splitter)` yields `{ text, phonemes, audio }` per sentence, which fits "speak each sentence as it arrives" | https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/README.md | 2026-11-20 |

## 5. Caching and storage limits

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Model cache | transformers.js `useBrowserCache`: "Whether to use Cache API to cache models. By default, it is `true` if available." `cacheKey` defaults to `transformers-cache`. `useWasmCache` also caches the ONNX Runtime WASM. `customCache` can replace it (any object with Cache API `match` and `put`) | https://huggingface.co/docs/transformers.js/api/env | 2026-11-20 |
| Voice cache | kokoro-js voices: `caches.open("kokoro-voices")`, then `fetch` on a miss, plus an in-memory map | https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/src/voices.js | 2026-11-20 |
| OPFS / IndexedDB | Neither library uses them by default (OPFS only through a custom cache). The Piper-based `vits-web` uses OPFS | https://huggingface.co/docs/transformers.js/api/env ; https://github.com/diffusionstudio/vits-web | 2026-11-20 |
| Safari quota (17+) | Browser app: origin quota up to 60% of disk, all origins up to 80%. Covers Cache API, IndexedDB, File System, Service Worker. No prompt; QuotaExceededError when over | https://webkit.org/blog/14403/updates-to-storage-policy/ | 2026-11-20 |
| Safari eviction | Best-effort by default, evicted per whole origin, least recently used first. `persist()` is granted "based on heuristics like whether the website is opened as a Home Screen Web App" | https://webkit.org/blog/14403/updates-to-storage-policy/ | 2026-11-20 |
| Safari 7-day cap | ITP deletes "all of a website's script-writable storage after seven days of Safari use without user interaction on the site". The list includes "Service Worker registrations and cache". Home Screen web apps keep their own day count | https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/ | 2026-11-20 |
| MDN restatement | Safari evicts script-created data with no user interaction "in the last seven days of browser use" | https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria | 2026-11-20 |
| Chrome quota | An origin can use up to 60% of disk. Chrome uses at most 80% in total | https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria | 2026-11-20 |

## 6. Threads and audio

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Web Worker | Yes. The official kokoro-js demo runs `KokoroTTS.from_pretrained` inside `worker.js` and posts the result back as a blob URL of a WAV | https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/demo/src/worker.js | 2026-11-20 |
| WebGPU in workers | `WorkerNavigator.gpu` is supported in Chrome Android 121 and Safari or iOS Safari 26 | https://raw.githubusercontent.com/mdn/browser-compat-data/main/api/WorkerNavigator.json ; https://developer.mozilla.org/en-US/docs/Web/API/WorkerNavigator/gpu | 2026-11-20 |
| Output format | `RawAudio` with `audio` (Float32Array) and `sampling_rate`. kokoro-js uses `SAMPLE_RATE = 24000`. `toBlob()` encodes WAV | https://raw.githubusercontent.com/huggingface/transformers.js/main/packages/transformers/src/utils/audio.js ; https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/src/kokoro.js | 2026-11-20 |
| Into Web Audio | `createBuffer(1, length, 24000)`. All browsers must support 8,000 to 96,000 Hz, and the buffer is resampled to the context rate. Copy the Float32Array in (the Float32Array can be transferred from the worker) and play it with `AudioBufferSourceNode` | https://developer.mozilla.org/en-US/docs/Web/API/BaseAudioContext/createBuffer | 2026-11-20 |
| Filter | Source to `BiquadFilterNode` (lowpass, highpass, bandpass, peaking and others) to destination. Baseline widely available since July 2015 | https://developer.mozilla.org/en-US/docs/Web/API/BiquadFilterNode | 2026-11-20 |
| Main thread | The AudioContext lives on the main thread. The model and phonemiser run in the worker | https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/demo/src/worker.js | 2026-11-20 |
| iOS audio session | `navigator.audioSession` is in Safari 16.4 and later, not in Chrome. The spec says AudioContext defaults to `ambient` and that `playback` "should not mix". **Not confirmed** by a primary source how either type behaves with the iPhone silent switch | https://w3c.github.io/audio-session/ ; https://raw.githubusercontent.com/mdn/browser-compat-data/main/api/Navigator.json | 2026-11-20 |

## 7. Alternatives that can run in the browser

| Model | Licence | Size | Browser path | Source URL | Date read |
|---|---|---|---|---|---|
| Kitten TTS nano 0.8 | Apache-2.0 | 15 M params, "around 50MB" (int8 about 25 MB per the repo) | ONNX. No browser statement from the maintainers | https://huggingface.co/KittenML/kitten-tts-nano-0.8 ; https://github.com/KittenML/KittenTTS | 2026-11-20 |
| Kitten TTS 2 (mini, nano, pico) | Code Apache-2.0. **Models under the "Stellon Labs Community License"** (terms not read) | mini 82 M: 83 MB int8 or 47 MB int4. nano 17 M: 17 MB int8. pico 7 M: 8 MB int8 | ONNX. No browser statement | https://github.com/KittenML/KittenTTS | 2026-11-20 |
| Supertonic | Model OpenRAIL-M, sample code MIT | 66 M params. File sizes not stated | "onnxruntime-web for client-side inference" (WebGPU or WASM). Figures: M4 Pro WebGPU 996 to 2509 characters per second (laptop, not a phone) | https://huggingface.co/Supertone/supertonic | 2026-11-20 |
| Piper voices via `vits-web` | Engine now GPL-3.0-or-later (piper1-gpl). The project grants no licence on voices: each voice's MODEL_CARD chain applies, and the Lessac base is research-only | Not stated | `vits-web` runs Piper voices with ONNX Runtime and caches them in OPFS (its own licence is unclear) | https://raw.githubusercontent.com/OHF-Voice/piper1-gpl/main/docs/LICENSING.md ; https://github.com/rhasspy/piper ; https://github.com/diffusionstudio/vits-web | 2026-11-20 |
| sherpa-onnx (WASM) | Apache-2.0 (engine) | n/a | Browser demos for Piper, Matcha and Pocket TTS | https://github.com/k2-fsa/sherpa-onnx | 2026-11-20 |
| MMS-TTS English | CC-BY-NC-4.0 (non-commercial) | 36.3 M params | Transformers.js example (`Xenova/mms-tts-eng`) | https://huggingface.co/facebook/mms-tts-eng ; https://huggingface.co/Xenova/mms-tts-eng | 2026-11-20 |

## Contradictions with plan.md

This section compares the note with plan.md as it stood on 2026-11-20. The plan has changed since.

1. **"The 92 MB download" (section 10 spike question 6).** 92.36 MB is the q8 file, which the official demo uses only on the WASM path. On the WebGPU path the demo and README use fp32 at **325.5 MB**. Every path also downloads about 0.5 MB per voice, about 1.3 MB of phonemiser and 11 to 22 MB of ONNX Runtime WASM. A "capable device" on WebGPU would face a download of about 350 MB unless the build forces q8 or fp16 on WebGPU (whether that works is untested). https://huggingface.co/api/models/onnx-community/Kokoro-82M-v1.0-ONNX/tree/main/onnx ; https://raw.githubusercontent.com/hexgrad/kokoro/main/kokoro.js/demo/src/worker.js
2. **"One-time model download and caching" (M9 concepts).** In a Safari tab, the Cache API holding the model is deleted after 7 days of Safari use without interaction with the site, and storage is best-effort by default. A returning customer on an iPhone may download again. https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/ ; https://webkit.org/blog/14403/updates-to-storage-policy/
3. **"Kokoro is Apache-2.0; the licence of the chosen Kokoro voice is to verify" (section 8).** No voice has a separate licence. The voices sit in the Apache-2.0 repo, but the training data includes synthetic audio from closed TTS providers with no per-voice provenance, and the maintainer does not answer such questions (#376, #394). The voice cannot be confirmed "clean" from primary sources. Separately, the phonemiser depends on GPL-3.0-or-later eSpeak NG. https://huggingface.co/hexgrad/Kokoro-82M ; https://github.com/hexgrad/kokoro/issues/376
4. **"Phone autoplay rules (a tap before audio)" (M0, M3 tap-to-wake).** On iOS, a tap *before* speech is not enough. The first `speechSynthesis.speak()` must be called *inside* the tap handler, or it is dropped silently with no error. The AudioContext for Kokoro must also be created or resumed inside the gesture. https://raw.githubusercontent.com/WebKit/WebKit/main/Source/WebCore/Modules/speech/SpeechSynthesis.cpp ; https://developer.chrome.com/blog/autoplay
5. **"Kokoro speed on a real iPhone" (spike question 6) assumes it runs.** An open issue reports that the official demo hangs on iOS 26.1. M0 should first test whether it runs at all. https://github.com/hexgrad/kokoro/issues/280
6. **"That browser speech cannot be routed through Web Audio" (spike question 6).** The spec settles this already, so it needs no spike. https://webaudio.github.io/web-speech-api/
7. **"Kokoro ... on capable devices" in a Web Worker (M9 concepts).** No contradiction: the official demo already uses a worker.

## What only a real-phone test in M0 can answer

- Whether kokoro-js runs at all on the test iPhone (iOS 26.x Safari), on WebGPU and on WASM, and whether the tab is killed for memory.
- Time to first spoken word and real-time factor for each engine and dtype (q8 on WASM, fp32 or fp16 on WebGPU) on both phones, with n.
- Whether WebGPU on the test Android phone qualifies (Android 12 or later, Qualcomm or ARM GPU) and gives correct output with fp16 or q8.
- Whether the iOS tap-to-wake handler that calls `speak()` and `AudioContext.resume()` unlocks both engines for the rest of the visit.
- Whether Kokoro audio played through Web Audio is muted by the iPhone silent switch, and whether `navigator.audioSession.type = "playback"` changes that. Same question for browser speech.
- Which browser voices each test phone lists, how long `voiceschanged` takes, and whether short per-sentence utterances queue without gaps or lost `end` events.
- Whether the Cache API copy survives a reload, a closed tab and a day away on each phone (the 7-day rule itself cannot be tested inside a time box).
- The size of the iOS ducking effect on any other page audio.
