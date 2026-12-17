# Milestone 4 — Windows computer interaction

Nexus extends its existing PowerShell/.NET UI Automation bridge with scoped control trees, typed control lookup, native actions and observable postconditions. The existing authenticated text and offline voice entry points share the same registry. [Commands and test setup](../README.md) · [Integration contracts](../docs/INTEGRATION.md)

## Implementation

- The bridge binds the window handle and PID to the process start stamp, reads the Windows UI Automation Control View, caches properties during traversal, and reports partial trees. Controls include role, name, automation ID, parent, focus, enabled state and supported patterns. Password fields are redacted and app text is kept out of routine logs.
- The native fixture exercises writable values, button invocation, dropdown selection and vertical scrolling. Verification checks readback, the expected new status control, native selection state and scroll percentage, respectively.
- Notepad writes only to a blank editor and verifies the text. Chrome uses a separate profile under the Nexus data folder, locates its native address bar, writes and verifies the destination, sends Enter once under a foreground and control-focus check, and checks the resulting address and a results-page title. The isolated profile prevents search automation from reusing a user's existing Chrome sessions.
- The worker and overall workflow have timeouts. Cancellation terminates pending worker IPC. A lost acknowledgement triggers an identity observation and an unverified result. A known unissued transient lookup may be refreshed once. An uncertain mutation is never replayed. These actions reuse the existing typed registry and private IPC. No additional reference source was copied.
- Windows PowerShell/.NET UI Automation remains the integration boundary. The only added input fallback is native Win32 keyboard input. It uses a scope and focus check before sending literal text or Enter. [Windows UI Automation patterns](https://learn.microsoft.com/en-us/dotnet/framework/ui-automation/ui-automation-control-patterns-overview) · [SendInput](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput)

## Windows validation and timing

Tests ran on Windows 11 Pro x64 build 26300. The baseline passed 20 tests with live desktop and offline voice fixtures. The WPF fixture, PowerShell bridge, Notepad and Chrome are real Windows processes. The search fixture is a loopback HTTP page. The timeout and cancellation tests distinguish a real IPC deadline from mocked recovery and acknowledgement failures.

A 28-node WPF tree took 6,743 ms on the first bridge round trip and 5,068–7,493 ms on the subsequent two. The last worker-side observation took 2,652 ms, which excludes subprocess startup and shutdown. The standalone control lookup took 1,317 ms in the worker.

| Native fixture action | Lookup | Mutation | Verification |
|---|---:|---:|---:|
| Text write | 2,306 ms | 514 ms | 158 ms |
| Button invoke | 2,101 ms | 2,361 ms | 419 ms |
| Dropdown select | 1,087 ms | 1,177 ms | 118 ms |
| Scroll down | 1,676 ms | 270 ms | 91 ms |

Each row is one sample. All four fixture actions used native patterns with no keyboard fallback. These timings include provider IPC and vary with application load. Releases and locale differences can change exposed control names and pattern behavior.

## Cold voice startup investigation

The existing RAM utterance ran three times in a fresh Python process. The profiler was separate from the production voice path. It recorded these single-utterance samples and includes profiling overhead in the measurements.

| Phase | First utterance | Subsequent utterances |
|---|---:|---:|
| Whisper model constructor | 965 ms | Resident |
| Decode/transcribe and first-call import overhead | 4,181 ms | 3,113–3,151 ms |
| RAM command | 14 ms | 9–17 ms |
| Piper model load | 2,872 ms | Resident |
| Synthesis and first-call import overhead | 1,773 ms | 982–1,206 ms |

Model initialization accounts for about 3.8 seconds in this sample, with the Piper load the larger of the two. Frontend capture and hardware playback are outside the table. A separate Electron smoke using a virtual microphone completed playback for both requests. Release-to-playback took 16.35 seconds cold and 5.60 seconds warm. The cold sample falls within Milestone 3's 7.1–16.6-second range. These individual samples do not establish a performance regression. Production voice loading was unchanged. [Profiler](profile_voice_startup.py) · [Previous measurements](MILESTONE_3_REPORT.md)

## Workflow validation

The blank Notepad editor verified typed Unicode text through the authenticated HTTP API. The same workflow executed the text recognized from a SAPI voice fixture. Chrome verified a matching URL and results-page title through Windows UI Automation for the typed and spoken loopback search, with one submitted query per request. Real Chrome visits to controlled error pages produced distinct blocked and connection-error results. These fixtures did not depend on an external search or speech service.

The public Google search was submitted once. Chrome exposed a blocking page, so Nexus reported that the search was blocked. The blocked outcome took 12.4 seconds. Public search results were not verified on this host.

All 20 Milestone 2 and 3 regression tests passed in the combined run. That run passed 31 of 33 tests. A tree read exceeded the worker deadline, and Windows denied foreground focus in the focus-change fixture before its planned focus transition. After adding a separate allowance for process startup, binding the fixture from its observed process identity, and making the focus fixture explicitly activate its own window, both tests passed in a focused rerun. In the final focus probe, the editor moved focus after text entry and the bridge withheld Enter. The standard suite passed 19 tests with 14 opt-in desktop and voice tests skipped.

Current workflows bind the English Notepad editor and Chrome address-bar labels observed on this Windows build. Other application versions and languages can expose different selectors. The general native controls are internal interfaces. The desktop and programmatic command entry points expose the two deterministic workflows.

