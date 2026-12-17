# Performance analysis

No measured latency, resource usage or comparison claims are available. The source supports these profiling hypotheses.

| Reference | Hot paths and candidate bottlenecks |
|---|---|
| Freefall | Screenshot readback, JPEG conversion, model image encoding and repeated frame checks. The loop stores action timings and the source includes benchmarking scripts. Compare cached UIA snapshots with screenshot fallback and cap settle windows. |
| VCMtalker | Google network transcription, repeated model setup/embedding probes, synchronous Playwright calls and O(number of files) search. Separate model cold start from steady state and benchmark a bounded index. |
| NOVA | Whisper model initialization, temporary WAV I/O, multi-provider orchestration and local vector/vision initialization. Profile CPU INT8 with in-memory audio and verify model memory after unloading. |
| Open.Jarvis | Lightweight deterministic path with latency instrumentation. CPU sampling interval, GUI thread scheduling, TTS and fallback dominate other paths. Verify launch latency using an actual target window. |

## Nexus measurement plan

- Run cold and warm scenarios on Windows x64 CPU-only, low-memory integrated GPU and one discrete GPU configuration. Record Windows build, device drivers, power profile, input length, model digest, quantization, context, concurrency and build commit.
- Timestamp capture, VAD end, partial and final STT, model time to first token, action start, observation, verification and first TTS audio. Report percentile timings across repeated samples plus failures, false activations, safe retries and verified success.
- Sample process CPU and working set through psutil. Report GPU and dedicated/shared memory if Windows counters or Ollama expose them. Treat unavailable counters as unknown. Keep capture benchmarks separate from language throughput.
- Start with one active model call and one desktop mutation. Warm only the configured default when available memory permits. Use bounded queues, expiring observations, clipped contexts, model residency limits and idle unloading. Defer ingestion and vision when interactive latency or memory pressure rises.
- Proposed initial acceptance targets for review are p95 local routing below 100 ms excluding tool work, p95 cancellation feedback below 250 ms and p95 warm end-of-speech to final transcription below 1.5 s on the recorded reference laptop. Compare alternatives against task success and idle memory before expanding dependencies.

