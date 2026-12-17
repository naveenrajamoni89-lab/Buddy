# Dependency analysis

The upstream manifests describe different applications. Their current lockfiles or requirements should be kept with the references. Nexus needs its own resolved Windows lock.

| Reference | Manifest and risk |
|---|---|
| Freefall | [Python manifest](../references/freefall/pyproject.toml) pins Python 3.11+ dependencies and separates voice extras and Darwin packages. [Cargo workspace](../references/freefall/clients/Cargo.toml) and Windows packaging add a second build toolchain. Preserve platform markers when extracting code. |
| VCMtalker | [requirements.txt](../references/vcmtalker/requirements.txt) pins a broad environment containing PyQt5, LangChain, Playwright, Chroma, ONNX, PyAudio and Windows-specific tooling. Its synchronous Playwright objects need consistent thread ownership and an installed browser. PyQt5 carries GPL/commercial terms. |
| NOVA | [requirements.txt](../references/nova/requirements.txt) includes older NumPy, OpenCV, Playwright, Chroma and Faster-Whisper selections, mixed pinned/unpinned dependencies and optional services. Chroma 0.5.0 and Playwright 1.40.0 differ from VCMtalker's 1.5.9 and 1.62.0. Storage and browser binaries cannot be assumed interchangeable. |
| Open.Jarvis | [requirements.txt](../references/open-jarvis/requirements.txt) uses lower bounds and includes cloud speech, Spotify and Groq clients. Extract the pure router and adapters first. Its Windows CI and package tooling can guide the release matrix. |

- Start with Python 3.12 x64 as a proposed Windows target, subject to a clean wheel resolve. Use FastAPI, Pydantic, asyncio and httpx. Keep optional audio, browser and retrieval groups separate. Use one model runtime, Ollama, and one browser engine, Playwright Chromium.
- Use sounddevice, Faster-Whisper/CTranslate2, Silero VAD and Windows SAPI for the first voice release. Model the wake detector as an optional interface and provision rights-cleared openWakeWord weights before enabling it. Pin model snapshots and require local files at inference time.
- Use SQLite/FTS5 plus Chroma for vector indexing, and pypdf and python-docx for extraction. Use the Ollama embedding endpoint to avoid loading a duplicate embedding backend. Playwright browser archives, model weights, native build dependencies, Python wheels and Electron licenses each need independent inventory.
- Prefer Freefall's existing Rust Windows code for the helper. C#/.NET remains an alternative for specific native interfaces if the fixture exposes gaps. Keep Electron/React/TypeScript for the UI. Avoid adding LangGraph until the orchestration state machine needs capabilities it lacks.
- Integration gate: resolve on clean Windows, verify offline install from staged artifacts, generate a versioned SBOM and notices, and test the wheel/driver combinations and Playwright browser pairing. No combined dependency resolution was performed during this audit.

