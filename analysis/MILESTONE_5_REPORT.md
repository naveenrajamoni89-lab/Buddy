# Milestone 5 — Local model integration

Nexus now accepts **Ask**, **Explain**, **Summarize**, and **Analyze system status** from text or voice. Existing deterministic commands retain priority. The reasoning path returns an answer through the same result interface, including spoken playback for voice requests. [Setup and commands](../README.md) · [Integration interfaces](../docs/INTEGRATION.md)

## Runtime

- Ollama 0.35.1 was started on `127.0.0.1:11434` with its cloud features disabled. The default is Qwen2.5 0.5B Q4_K_M, manifest digest `a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67`, provisioned in the user’s Ollama store. The installed model occupies about 398 MB. Inference on this host used the CPU. [Model card and license](https://ollama.com/library/qwen2.5:0.5b)
- The Ollama client uses a fixed IPv4 loopback address, disables proxy inheritance and redirects, and verifies the configured model against locally installed metadata. It loads on demand with a 1,536-token default context and 45-second residency request. Its single generation slot is released when a request is cancelled. The authenticated `GET /models` endpoint reports discovery, quantization, and residency. [Chat](https://docs.ollama.com/api/chat) · [Installed models](https://docs.ollama.com/api/tags) · [Running models](https://docs.ollama.com/api/ps)
- Ollama streams bounded frames to the Python adapter. The existing desktop command API returns the completed answer and runtime metrics. Prompts and answers remain session data. The model receives no tools and has no access to the command registry.
- The initial free-form resource explanation misinterpreted RAM units and inferred a GPU utilization value from unrelated data. System analysis now renders CPU, RAM, and disk figures directly from the measured snapshot. The model can choose only an allowed follow-up through a validated structured response. The API also returns the original measurements.

## Validation

Cold text requests answered “Two plus two equals four.” Two samples took 5.65 and 12.60 seconds total, with first tokens after 3.37 and 4.55 seconds. Ollama reported model loads of 2.50 and 3.41 seconds. Warm spoken requests produced Piper audio, with first tokens after 311 and 716 ms. The corrected system analysis returned measured values and a structured CPU recommendation. These are individual Windows 11 samples.

The live Windows regression run passed 14 tests across the reasoning transport and Windows integration modules. It included app launching, screenshots, visible applications, UI Automation metadata, offline voice commands, and a local spoken answer. The final focused reasoning run passed eight tests, and the default suite passed 26 with 15 opt-in checks skipped. The Electron RAM shortcut smoke passed. The full Milestone 4 interactive fixture matrix was not rerun during this milestone.

