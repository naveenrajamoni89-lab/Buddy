# Milestone 8 · Wake word and interruption

Wake listening is an opt-in desktop control that starts disabled. While enabled, Electron checks microphone levels locally and records bounded utterances to memory. The authenticated wake endpoint uses the existing local Faster-Whisper model and returns only whether the utterance began with “Hey Nexus” and whether a command followed. A second transcription verifies the prefix before a same-utterance command can use the existing command router. A wake phrase on its own opens a seven-second window for the next command. [Web Audio analyser](https://developer.mozilla.org/en-US/docs/Web/API/AnalyserNode/getFloatTimeDomainData) · [MediaRecorder](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder)

A wake phrase detected during response playback stops the audio and prompts for a fresh command. Electron requests echo cancellation and noise suppression from the microphone. Escape, **Stop speech**, and initiating push-to-talk also stop playback. Disabling wake listening stops the audio tracks and discards any buffered utterance. The app keeps the existing push-to-talk and text controls available.

## Verification on Windows

- The default Python suite passed 46 tests and skipped 18. The offline wake tests separately passed six cases, including a real Faster-Whisper and Piper run through the authenticated backend. The test verified a successful wake-prefixed RAM command and rejection of the same speech without the prefix on the gated route.
- The Electron smoke run used a synthetic microphone WAV. It verified that wake listening starts disabled, opened the microphone on demand, routed the wake-prefixed RAM request, and played the response. The final run took 11.3 seconds from listening to playback, including the initial silence, spoken phrase, segmentation wait, and cold model work. Escape stopped playback, and disabling wake listening ended the microphone track. The push-to-talk smoke test also passed and played the full response.

The wake detector uses full utterance transcription, so it waits for the phrase to end before activating. Physical microphones, loudspeaker echo, and wake interruption during actual loudspeaker playback were outside the automated fixture. Recognition can vary with room noise and pronunciation.
