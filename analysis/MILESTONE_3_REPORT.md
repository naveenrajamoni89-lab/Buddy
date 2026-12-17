# Milestone 3 offline voice integration

Nexus accepts a push-to-talk recording and speaks the result while preserving the text entry point. Hold the microphone button or focus it and hold Space. The desktop starts recording after permission has been granted. Release to submit. The default profile uses English Faster-Whisper tiny.en on CPU INT8, and Piper with the English Lessac voice. [Setup](../README.md) · [Interface contracts](../docs/INTEGRATION.md)

## Implementation

- Electron captures mono Opus/WebM using the selected Windows input. Python decodes and resamples it via PyAV. The authenticated local endpoint accepts WebM/Opus and WAV. Size and duration caps bound processing.
- Faster-Whisper transcribes locally with speech detection. The recognized text passes through the same allowlisted registry as typed input. Silence produces no command. Piper synthesizes a result in memory and Electron plays the WAV. For a list of running applications, the spoken response names a bounded subset and the full list remains visible.
- No microphone recording is written to disk by Nexus. Activity logs contain tool outcomes and latency, and transcripts appear in session activity. The two voice engines load on demand. Model files are provisioned separately and verified by SHA-256. The Windows runtime uses local files with Hugging Face offline mode enabled.
- The text-only installation continues to run. The microphone control reports missing voice dependencies or assets and stays disabled until provisioned.

## Windows 11 validation

The 20-test suite passed with live desktop and voice checks enabled. The voice tests generated independently synthesized Windows SAPI fixtures, then sent WAV audio through the real FastAPI server, model, command registry and Piper. The test backend blocked Python DNS and connections outside loopback and verified that the guard rejected an outbound address. Chrome and Notepad launches were verified through observed Windows windows. The tests also checked a real screenshot, visible application enumeration, RAM, unsupported audio, malformed audio and silence.

Electron passed its text smoke test. Its voice smoke used a Chromium virtual microphone supplied with the SAPI RAM fixture. The keyboard press-and-release check verified that the renderer recorded and encoded audio, the local backend recognized it, Activity displayed the result and Electron played the response to completion.

## Latency samples

| Spoken fixture | Transcription | Synthesis | Voice request total |
|---|---:|---:|---:|
| How much RAM is available? (cold API) | 4,242 ms | 8,786 ms | 13,030 ms |
| Which applications are running? | 1,235 ms | 1,198 ms | 2,790 ms |
| Take a screenshot. | 1,113 ms | 415 ms | 2,488 ms |
| Open Notepad. | 1,629 ms | 466 ms | 3,330 ms |
| Open Google Chrome. | 1,002 ms | 182 ms | 2,404 ms |

The total includes command verification. The cold API request includes loading both models. Cold Electron smoke runs reported 7.1, 7.4 and 16.6 seconds from release to playback start. The 16.6-second run used the default launcher environment and completed playback. The toggle-based run spent 3.5 seconds on transcription and 3.4 seconds on synthesis. These are individual samples on the development laptop.

The microphone and speaker checks used a virtual microphone and an Electron playback event. Physical microphone acoustics and audible speaker output remain to be checked in person. The test isolates outbound Python connections while leaving the Windows network adapter connected. Wake-word detection and a general-purpose LLM are outside Milestone 3.

