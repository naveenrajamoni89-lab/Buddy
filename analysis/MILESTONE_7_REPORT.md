# Milestone 7 · Local memory and document understanding

Nexus saves explicit notes in SQLite and indexes documents selected in the Electron file picker. The authenticated FastAPI endpoint receives a filename and file bytes. The backend extracts bounded text and stores searchable passages with document IDs and locations. Indexing identical bytes under the same name reuses the existing entry. Removing a document deletes its passages and search entries from the active index.

SQLite FTS5 provides keyword retrieval. When the separately provisioned Nomic model is available, local Ollama embeddings add semantic ranking. Vectors are matched by model digest. Answers use excerpts retrieved from the index and validate returned source IDs. If generation is unavailable or returns invalid references, Nexus displays the excerpts directly. Citation validation checks source IDs. The user can inspect the passages to confirm the model's interpretation.

## Windows verification

- The Windows regression run with live browser and voice checks passed 43 tests and skipped 14. The final knowledge unit set passed all 6 cases, covering persistence, document versions, removal, extraction, vector model matching and source references.
- The live reasoning and knowledge test run passed 14 tests with Qwen2.5 0.5B, Nomic Embed Text and the loopback-only Python backend launcher. The launcher verifies that a non-loopback socket connection is rejected. Ollama ran on loopback with cloud features disabled.
- The Electron smoke test reported available RAM through the existing command path. It then passed a synthetic `File` through the renderer's picker change handler and verified indexing over the Electron bridge and FastAPI. The native file dialog was not driven manually.

## Current limits

Uploads are limited to 8 MiB and 120,000 characters of extracted text. PDF indexing supports text-based documents up to 80 pages. Questions use up to three excerpts. Summary commands use opening excerpts, so longer documents may require a targeted question to cover later material. Notes and extracted passages are stored in a local SQLite file and rely on Windows file permissions for access control.
