# Nexus AI architecture proposal

**Foundation: selective Open.Jarvis fork.** Open.Jarvis provides deterministic routing, action validation and Windows system coverage. Adapt Freefall's Windows UI Automation, capture, interruption and observation logic as the computer-control subsystem. Use VCMtalker and NOVA to inform API-level design. The [reuse register](REUSABLE_COMPONENTS.md) and [license audit](LICENSE_AUDIT.md) document provenance and feasibility.

## Components and communication

- **Electron, React and TypeScript** handle the desktop UI and floating voice window. Renderer isolation, sandboxing and a narrow preload API keep OS permissions in the main process. Show active tasks, progress and cancellation, voice state, conversation and automation history, memory, document and model management, monitoring, permissions and settings.
- **Python 3.12, FastAPI, Pydantic and asyncio** host routing, orchestration, providers, speech interfaces and persistence. The Electron main process owns a per-launch local connection with an ephemeral port and session token. Bind HTTP to loopback, authenticate task, state and event endpoints, and keep credentials in privileged processes. Stream ordered events with task IDs and reconnect cursors.
- **Freefall-derived Rust Windows helper** uses private child process pipes for typed requests and results. Own COM/UIA on a dedicated worker. Expose scoped window inventory, UIA patterns, input fallback and capture. Prefer app APIs where available and use psutil for basic resource and process reporting. Revisit .NET only for a demonstrated native gap.
- **Playwright async Chromium** owns a dedicated Nexus browser profile and scoped DOM actions. Use an explicit user-controlled sign-in in that profile. Confirm data submission, enforce permission policy on navigation and downloads, keep authenticated contexts isolated and block credential export. When a page blocks access, surface the failed action and allow the user to intervene through their browser.

## Routing and verification

Send deterministic commands through the reused rules first. Send reasoning and summarization through the local model adapter, with document and browser content passed as data. Use a bounded typed plan for multistep requests. A single task state machine transitions through CREATED, PLANNING, WAITING_FOR_CONFIRMATION, RUNNING, VERIFYING and terminal COMPLETED, FAILED or CANCELLED. Keep step results and observations associated with task and step IDs.

Authorization checks bind approval to normalized action parameters, target and expiry. Use app APIs, UIA or the browser DOM as appropriate for the target. Fall back to local OCR or vision and finally guarded mouse/keyboard interaction. Verify each effect with a window/process, UIA, DOM or content postcondition. Re-observe before retry, retry only documented safe operations and surface ambiguous side effects for inspection. Cancellation stops queued work, interrupts running calls where supported and releases held input. Generate a concise user response from verified results and stream speech by sentence.

## Local inference and voice

Ollama is the sole initial inference backend. Use httpx with loopback-only configuration and bounded streaming. Discover installed models, report residency/latency, configure quantization and context, and unload on idle or memory pressure. Start by evaluating Qwen2.5 1.5B and 7B for fast and main routes. Load a license-cleared vision model on demand after evaluating UIA and OCR coverage. Keep deterministic commands independent of model health.

Use sounddevice capture, Silero VAD, Faster-Whisper CPU INT8 as the baseline and SAPI TTS. Start with push-to-talk, then add optional local wake detection and barge-in. Implement incremental partial transcription with bounded overlap and final utterance reconciliation. Test feedback during playback, device changes, CPU-only operation and multilingual checkpoints under offline conditions. Provision models and browsers separately and surface missing local artifacts clearly. Defaults are `LOCAL_ONLY=true` and `EXTERNAL_API_FALLBACK=false`. Public website access is scoped to the browser and the task.

## Memory and policy

Use in-process working context by task. Store explicit preferences, approved workflow definitions, document metadata and activity outcomes in SQLite under per-user local application data. Use Chroma as a rebuildable vector index and SQLite FTS5 for lexical retrieval. Index approved roots only. Use canonical paths, content hashes, versioned embedding identity, extraction limits and cited document/chunk identifiers. Reconcile deletions and re-indexing after interruption. Give the user memory inspection, editing, deletion and retention controls.

Allowlist tools and validate each argument and resolved target. Run as a standard user. Use enumerated Windows operations with fixed executable choices and argument vectors. Keep model and document text outside command execution authority. Require explicit confirmation for deletes, sending, payments, installs, administrative work and comparable sensitive effects. Keep audit logs bounded and redacted. Acquire permission again for sensitive effects in saved workflow replays. Test input focus changes, path reparse points, prompt injection and cancellation around side effects.

## Implementation roadmap

| Milestone | Deliverable and exit check |
|---|---|
| 2. Foundation | Wire shell, backend and scoped helper protocol. Validate task lifecycle, local authentication and a deterministic command in Windows CI |
| 3. Voice | Offline mic/STT/TTS, then wake and interruption. Verify airplane-mode speech and device selection |
| 4. Computer control | Reuse UIA and capture, add postconditions and takeover. Verify against signed-off Windows fixture apps on mixed DPI and multiple monitors |
| 5. Intelligence | Local Ollama reasoning, deterministic command priority and read-only system context. Verify model output cannot dispatch tools |
| 6. Browser | DOM tools, tabs, extraction and isolated profile. Exercise local fixture navigation, forms, redirects and confirmation |
| 7. Memory and RAG | SQLite, vector/lexical retrieval and cited answers. Test indexing and deletion across crashes and retries |
| 8. Advanced | Vision fallback, saved workflows, contextual references and optional local schedules. Measure gains before introducing multi-agent orchestration |
| 9. Production | Signed installer, offline provisioning, Windows hardware profiling, regression suites and final SBOM/notice verification |

Performance gates and measurements are specified in [performance analysis](PERFORMANCE_ANALYSIS.md). The proposed toolchain and model versions require clean Windows resolution and hardware tests before the implementation choices are locked.

