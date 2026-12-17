# Third-party notices

| Original project | Components reused | Original license | Modifications and attribution |
|---|---|---|---|
| [Open.Jarvis](https://github.com/dmrr35/Open.Jarvis/tree/5b9d42c948714c1c79eaa5530f31f02eba4c72d5) | Normalization and application alias routing from `open_jarvis/commands/local_intent_router.py` | MIT, copyright 2026 dmrr35 | Narrowed aliases, full-phrase matching, and Pydantic actions in [router.py](backend/commands/router.py). [Preserved MIT notice](backend/commands/LICENSE-Open.Jarvis.txt). |
| [Freefall](https://github.com/walidboulanouar/freefall/tree/e369e3ecf6733df6e6de389d2050f487c8f361cf) | `src/freefall/_win32.py` and the fresh MSS instance per capture pattern from `src/freefall/capture/backends.py` | MIT, copyright 2026 Freefall contributors | [Win32 DPI helper](windows-native/Nexus.Windows/dpi.py) copied unchanged. [Worker](windows-native/Nexus.Windows/worker.py) adapts capture to virtual-desktop PNGs and pipe transport. [Preserved MIT notice](windows-native/Nexus.Windows/LICENSE-Freefall.txt). |
| [VCMtalker](https://github.com/VenCasMet/VCM_AI) | None. Architecture consulted | README describes educational and demonstration use | None. |
| [NOVA](https://github.com/vincenzo-afk/NOVA) | None. Architecture consulted | No explicit project license found | None. |

Python packages are pinned in [requirements.txt](requirements.txt) and [requirements-voice.txt](requirements-voice.txt). Desktop packages are pinned in [package-lock.json](desktop/package-lock.json). Electron and Chromium ship their own license files in the runtime distribution.

The optional voice installation uses [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE) and the MIT-tagged [Systran tiny.en conversion](https://huggingface.co/Systran/faster-whisper-tiny.en/tree/0d3d19a32d3338f10357c0889762bd8d64bbdeba). It uses [Piper GPL-3.0](https://github.com/OHF-Voice/piper1-gpl/blob/main/COPYING) and provisions the Lessac English voice from the MIT-tagged Piper voices repository. The [Lessac model card](https://huggingface.co/rhasspy/piper-voices/blob/58a8b9408e89ae616f72cdef2df05ebce43aa58d/en/en_US/lessac/medium/MODEL_CARD) links to separate training dataset terms. Model assets are separately provisioned and unmodified. Obtain and review the exact runtime and model notices and obligations before bundling or distributing a voice-enabled installer.

Local reasoning connects to a separately installed [Ollama runtime](https://github.com/ollama/ollama/blob/main/LICENSE) and defaults to the Apache-2.0 [Qwen2.5 0.5B model](https://ollama.com/library/qwen2.5:0.5b). This milestone imports no reference repository source or model files into the project.

Browser automation uses [Playwright Python](https://github.com/microsoft/playwright-python/blob/main/LICENSE), under Apache-2.0, with the pinned packages in [requirements-browser.txt](requirements-browser.txt). Nexus uses the user's installed Chrome or a separately provisioned Playwright Chromium binary. Browser code and binaries are supplied by their upstream distributors.

The document index uses [SQLite FTS5](https://sqlite.org/fts5.html) through Python's standard library. Optional extractors [pypdf](https://github.com/py-pdf/pypdf/blob/main/LICENSE) and [python-docx](https://github.com/python-openxml/python-docx/blob/master/LICENSE) are pinned in [requirements-knowledge.txt](requirements-knowledge.txt). Semantic retrieval uses the separately provisioned Apache-2.0 [Nomic Embed Text model](https://ollama.com/library/nomic-embed-text).

