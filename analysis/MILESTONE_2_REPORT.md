# Milestone 2 implementation report

Nexus AI now runs deterministic Windows commands through an Electron desktop or authenticated local HTTP. The existing workspace root is the unified project. [Startup and programmatic submission](../README.md) · [Interface contracts](../docs/INTEGRATION.md)

## Implementation

- The React/TypeScript window provides text commands, eight shortcuts, cancellation, recent activity and resource results. Electron starts FastAPI on an ephemeral loopback port and keeps the per-launch bearer token in main. The sandboxed preload exposes three desktop operations.
- The Python registry routes seven requested commands and a system status view. It validates the action and optional app as enums. Windows launch resolves only known executables and verifies a window with matching process identity. Screenshot returns a verified PNG under the configured Nexus data folder.
- The native boundary uses a per-request Python/Win32 subprocess and a Windows PowerShell UI Automation metadata probe. It supports window enumeration, foreground lookup, screenshot and read-only window metadata. Deadlines and disconnect cancellation stop pending worker requests. Win32 process creation uses explicit executable paths and no shell.
- System status reports sampled CPU, available/total RAM, data-volume space, Windows display adapter names and RAM/CPU time per visible application process. The rotating local activity log records rejected commands, tool results, timing and runtime errors. No model runtime is loaded.
- Reused source is Open.Jarvis command normalization and app routing, Freefall's Win32 DPI helper and the MSS capture pattern. API authentication, tool dispatch, app discovery, postconditions, the UIA boundary, monitoring, tests and UI were written for Nexus. Full copied notices and pinned upstream sources are in the [reuse register](../THIRD_PARTY_NOTICES.md).

## Dependencies and decisions

The tested Python target is 3.13 x64, which was available on the Windows host. The earlier proposal used Python 3.12. The Python/Win32 and PowerShell adapter replaces the proposed Rust helper for the validated slice and requires no new compiler. FastAPI, Uvicorn, Pydantic, psutil and MSS are pinned in the Python lock. Electron 39.8.10, React 19.3.1 and esbuild 0.25.12 are pinned in the desktop lock. The backend and test environments were resolved independently of the reference package requirements.

## Runtime outcomes

The live suite verified launches for Chrome, Notepad, Calculator and VS Code. It also verified a real screenshot, process enumeration, system status, a Windows UI Automation metadata read and programmatic communication over a bound TCP port. The Electron smoke test clicked the RAM shortcut in the actual renderer and confirmed the returned RAM result. The API rejected missing authentication, an oversized body and unexpected fields.

The mocked tests target routing, launch argument vectors, process identity, verification and registry rejection. Upstream test and probe results are recorded separately in [runtime validation](RUNTIME_VALIDATION.md).

The clean dependency install passed `pip check`. The Nexus suite passed **19 tests** with interactive checks enabled. With interactive checks disabled, the suite passed 14 tests and skipped the five desktop checks.

| Operation | Observed latency |
|---|---:|
| RAM query, backend tool time | 0.6 ms |
| Screenshot, HTTP round trip | 649 ms |
| Running applications, HTTP round trip | 251 ms |
| System status, HTTP round trip | 505 ms |
| UIA metadata probe | 3,975 ms |
| Notepad launch and verification | 1,287 ms |
| Calculator launch and verification | 1,121 ms |
| Chrome launch and verification | 1,102 ms |
| VS Code launch and verification | 4,412 ms |

The backend process showed about 4 MiB working set and 0.016 CPU seconds in one observation sequence. Windows capture and UIA child-process usage are outside that backend process sample.

## Known limits and remaining work

Window metadata is read-only. A general UIA tree and mutation fallback are outside the command registry. Launch waits for a matching new or foreground window. If a launch cannot be verified it returns a failure with the observed limitation. A cancellation cannot roll back a window already opened by Windows. GPU reporting identifies adapters. It does not measure GPU utilization. Resource values are samples on one Windows 11 host. The desktop is a development build without a signed installer.

An initial VS Code probe timed out because the calling editor supplied Electron and VS Code environment variables to its children. Nexus now clears those variables before application launch. An early resource probe also exposed that the selected psutil Windows disk function requires a string path. Both paths passed the final clean-environment run.

## Next milestone

Add push-to-talk over the existing command interface, then verify local speech transcription and TTS on an offline Windows machine. Keep wake detection and barge-in behind separately measured tests. Milestone 3 was not started.

