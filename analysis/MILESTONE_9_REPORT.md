# Milestone 9 · Windows distribution

The portable Windows x64 build bundles Electron, Python 3.13, backend dependencies, and the existing Faster-Whisper and Piper models. It resolves Python and the model files relative to the extracted application. The existing machine-local packaging command remains available.

The installer extracts into a fresh directory and can create a per-user Start menu shortcut. The package leaves browser executables and Ollama models to their existing provisioning paths. The release is unsigned. A publisher certificate and a clean Windows machine or VM are required to validate those release steps.

The packaged Electron smoke test verified startup using bundled Python, a RAM command and document indexing. The bundled Python environment also imported Faster-Whisper, Piper and Playwright and reported that the voice model files were available.

The installer extracted the final ZIP into a fresh temporary directory with shortcut creation disabled. The executable launched from that directory with no Python override, reported available RAM, and indexed a synthetic document through the desktop picker. The test ran on the build PC.
