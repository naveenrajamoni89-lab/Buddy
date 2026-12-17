# Windows runtime validation

Run on 2026-12-16 on Windows 11 Pro x64 build 26300 in interactive session 1. Nexus used CPython 3.13.13 and Node.js 24.10.0. This records live samples and explicitly identifies tests driven by a fixture or mocks. See [repository audit](REPOSITORY_AUDIT.md) for checkout commits.

## Open.Jarvis

Source dependencies for the selected GUI, routing and subprocess paths were installed in the evaluation environment. No cloud credentials or offline speech model were provisioned. The CLI version command returned 1.0.0 and the upstream GUI smoke opened and destroyed the CustomTkinter main window. The upstream GUI smoke intentionally skips the voice loop. SpeechRecognition emitted an aifc compatibility warning on Python 3.13. CustomTkinter 6, pygame 2.6.1 and the tested local Windows tool dependencies loaded successfully.

| Component | Method | Result |
|---|---|---|
| GUI startup and Windows compatibility | Live upstream smoke | Main window initialized in 4,618 ms. CLI startup also reached the upstream argument parser |
| Local command routing | Upstream assertions | Selected routing, subprocess and safety suite passed 19 tests |
| Application launch | Live upstream Notepad dispatch | Launch accepted and matching Notepad process observed in 375 ms. Process observation allowed an existing instance |
| Process management | Live upstream guarded tasklist | Filtered listing returned exit 0 in 383 ms |
| Safety | Upstream mocked subprocess and runtime tests | Argument vectors kept shell disabled and blocked destructive actions under default policy. Destructive OS operations did not run |

The evaluation process consumed 2.719 CPU seconds during the GUI/launch/list probe and reached 97.2 MiB peak working set. The sample covers a mixed sequence and excludes interpreter/import startup CPU. [Live probe](probe_open_jarvis.py)

Nexus retains the bounded intent routing code and substitutes Windows app discovery plus process/window observation for the source launch map and delay. It isolates the router from audio, GUI and external provider imports.

## Freefall

The published Windows x64 v0.2.0 MSI matched upstream SHA-256 `2ffaef857ce97a0719af6f79349a1a11cac9f1d2ec482842788fdda46cc37ab4`. Administrative extraction into a temporary folder succeeded. The native binary and bundled Python brain were run directly from that folder. The installer requires a Windows-style absolute path for administrative extraction. The project-selected source MSS code needed its pinned `mss==10.2.0`. With 10.0.0 the probe failed to import `mss.MSS`.

| Component | Method | Result |
|---|---|---|
| Windows application startup | Live released native executable and bundled brain, scripted local provider | Full-screen and private Notepad dry-run sessions started and exited successfully |
| Capture | Live MSS from audited source plus native release session | Upstream source returned a 1000×562 image in 251.0 ms. Both released native sessions sent a frame and binary image data |
| Window identification | Live release private mode | The native client resolved a live Notepad target and completed the private session |
| UI Automation | Private-mode release probe and live Nexus metadata check | The upstream private Notepad session sent 23 UIA elements. Nexus independently resolved UI Automation metadata by verified HWND and PID |
| Mouse and keyboard | Live upstream SendInput against a controlled Tk fixture plus 11 mocked/ABI tests | The fixture recorded the click and exact inserted text in 256.8 ms. An initial run refused to send input when the fixture did not own the foreground |
| Action verification | Six upstream fake-model decision and verification assertions plus live fixture postconditions | Checked reported completion and absent/wrong evidence in fixtures. The released dry-run session plans actions without posting them |
| Display/capture support | Upstream tests | Three Windows display/backend tests and two mocked MSS pixel-buffer tests passed |

Freefall's Python live probe consumed 0.281 CPU seconds in its fixture phase and reached 64.7 MiB peak working set. The released native probes completed in 1,099 ms full-screen and 1,246 ms private. The sampled native clients used 0.234 and 0.328 CPU seconds and peaked at 74.8 and 51.1 MiB working set, respectively. Those values exclude the bundled brain process. Nexus reuses the DPI helper and fresh MSS capture pattern. Nexus uses its own Windows UI Automation metadata bridge for this milestone. [Source probe](probe_freefall.py) · [Packaged release probe](probe_freefall_release.py)

## Measurement limits

Per-operation elapsed times are single-run samples. CPU time and peak working set are process-scoped. Model inference, wake-word behavior and installer upgrade/signed deployment paths are outside these measurements.

