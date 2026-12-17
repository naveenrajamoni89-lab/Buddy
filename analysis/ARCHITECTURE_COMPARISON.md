# Architecture comparison

| Reference | Primary control flow | Best fit | Integration conflict |
|---|---|---|---|
| Freefall | Native client observes and acts, Python brain requests actions and checks new observations | UI Automation, action feedback, takeover and fixture design | Its agent protocol and policy overlap with Nexus orchestration. Reuse the narrow Windows capability boundary |
| VCMtalker | PyQt event loop delegates to Qt workers, synchronous browser/tool paths and an Ollama/RAG worker | Browser capability inventory and separated knowledge and memory indexes | Qt thread affinity, cloud recognition and educational-use language |
| NOVA | Large Python composition root wires providers, tool dispatch, missions, vision and storage | Model manager interface and division of planning, execution and verification | External services and runtime sprawl complicate offline deployment. Source reuse lacks explicit permission |
| Open.Jarvis | UI or listener hands off to local intent and typed domain dispatcher, with optional provider fallback | Deterministic routing, confirmation conventions, system diagnostics and Windows release testing | UI and provider coupling, JSON persistence, narrower completion verification |

Start with a selective Open.Jarvis fork for the low-latency command path. Keep one Python orchestrator and one Windows automation helper. Put Freefall UIA and observation utilities behind the helper boundary so tool authorization stays in Python and the helper enforces its own narrow action contract. Build the browser service on Playwright directly. Use validated action and result types across adapters, with postconditions expressed per tool and progress streamed separately.

