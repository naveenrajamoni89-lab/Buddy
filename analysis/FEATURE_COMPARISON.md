# Feature comparison

PARTIAL means there is source evidence and integration work remains. EXPERIMENTAL means the path depends on unverified platform behavior, optional components or preview code. MISSING means a suitable implementation was not located in the audited paths. UNSUITABLE describes a specific approach that conflicts with Nexus requirements. READY requires a working test in the intended context. This audit assigned no READY ratings. See [repository audit](REPOSITORY_AUDIT.md) for commit-pinned source evidence.

| Area | Freefall | VCMtalker | NOVA | Open.Jarvis |
|---|---|---|---|---|
| Languages | PARTIAL Python, Rust, Swift | PARTIAL Python | PARTIAL Python, JS/TS media tooling | PARTIAL Python |
| Frameworks | PARTIAL native clients and Python session/protocol | PARTIAL PyQt5 and LangChain | PARTIAL CLI, optional desktop and API modules | PARTIAL CustomTkinter |
| Source structure | PARTIAL platform clients and isolated brain | PARTIAL entry script with core, tools and widgets | PARTIAL module tree with large main composition | PARTIAL packaged runtime, UI and domain modules |
| Entry points | PARTIAL Python CLI and Rust Windows client | PARTIAL VCMtalker.py | PARTIAL main.py and interfaces | PARTIAL jarvis.py and app/main.py |
| Voice loop | PARTIAL voice/utterance/VAD | PARTIAL Qt push-to-talk worker | PARTIAL listener, VAD and wake word | PARTIAL wake listener and command listener |
| Offline STT | EXPERIMENTAL ONNX local models on Windows | UNSUITABLE Google recognition | PARTIAL Faster-Whisper whole utterances | PARTIAL Vosk offline profile |
| Offline TTS | EXPERIMENTAL platform/provider dependent | PARTIAL pyttsx3 | PARTIAL pyttsx3 queue | PARTIAL offline provider path |
| LLM integration | PARTIAL provider adapters | PARTIAL Ollama worker | PARTIAL Ollama plus cloud providers | PARTIAL optional Groq |
| Local model lifecycle | PARTIAL compatible endpoint adapter | PARTIAL setup and model selection | PARTIAL model manager and streaming | MISSING local generative LLM lifecycle |
| Orchestration | PARTIAL capture/plan/act/verify | PARTIAL intent routing and worker threads | PARTIAL missions, scheduler and tool turns | PARTIAL runtime routing and workflows |
| Tool execution | PARTIAL structured desktop commands | UNSUITABLE broad command/code surfaces | PARTIAL dispatcher with guardrails | PARTIAL typed dispatcher, needs narrowed adapters |
| Windows automation | EXPERIMENTAL Rust UIA and Win32 input | PARTIAL launch/system tools | EXPERIMENTAL Win32 and PyAutoGUI | PARTIAL launch and system diagnostics |
| Browser automation | EXPERIMENTAL desktop controls | PARTIAL Playwright DOM | PARTIAL Playwright DOM | PARTIAL URL/search launch |
| Screen capture | EXPERIMENTAL Windows native preview | PARTIAL browser screenshots | PARTIAL MSS/Pillow paths | PARTIAL PyAutoGUI screenshot |
| OCR and vision | PARTIAL model frames and accessibility | MISSING dedicated screen OCR/VLM | EXPERIMENTAL OmniParser and Gemini | MISSING dedicated OCR/VLM |
| Working memory | PARTIAL task/session state | PARTIAL application sessions | PARTIAL session/history trimming | PARTIAL short-term memory |
| Long-term memory | PARTIAL notes/routines | PARTIAL persistent semantic memory | PARTIAL Chroma and optional remote sync | PARTIAL JSON notes/preferences |
| RAG | MISSING document pipeline | PARTIAL extraction and Chroma retrieval | PARTIAL document loading and vector search | MISSING document retrieval pipeline |
| Storage | PARTIAL app-local notes/routines | PARTIAL Chroma, text and config | PARTIAL Chroma and task persistence dependencies | PARTIAL JSON |
| Errors and verification | PARTIAL settle/check/final verdict | PARTIAL worker errors and action results | PARTIAL phase checks and backend error handling | PARTIAL dispatcher errors, narrower outcome verification |
| Security | PARTIAL gate, privacy and interruption | UNSUITABLE broad execution and cloud STT | PARTIAL guardrails, mixed local and external services | PARTIAL validation and confirmations |
| Resource behavior | PARTIAL capture/inference timings | PARTIAL Qt workers, blocking browser calls | PARTIAL lazy STT, broad dependencies and workers | PARTIAL latency telemetry and lightweight local route |
| Tests | PARTIAL Python/Rust/Windows fixtures | EXPERIMENTAL manual setup smoke | PARTIAL pytest module coverage | PARTIAL Windows tests, release smoke and privacy cases |
| Windows support | EXPERIMENTAL preview release | PARTIAL Windows installer and tooling | EXPERIMENTAL Windows-specific adapters | PARTIAL Windows CI and portable packaging |

