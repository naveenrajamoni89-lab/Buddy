# Milestone 6 — Browser automation

Nexus now supports explicit browser commands through the existing text, voice and authenticated HTTP interfaces. Playwright starts Chrome on demand with a dedicated profile under the Nexus data directory. Existing Chrome search requests through Windows UI Automation keep their original route. [Commands and setup](../README.md) · [Integration contracts](../docs/INTEGRATION.md)

## Implementation

- Navigate to HTTP(S) pages, run web searches, list or select tabs, go back, and close tabs or the current session.
- Verify successful page responses, read bounded visible text, list visible link labels, and follow an exact, unique link. HTTPS certificate and connectivity errors surface as failures.
- Fill and verify a visible search field in a simple same-origin GET form, then submit it on a separate command. This is a scoped search-form adapter.
- Save verified PNG screenshots under the configured data directory. Summarize a bounded page excerpt with the existing local Ollama model. The model receives the page as data and has no browser-action interface.
- Use a persistent Chrome profile with the browser sandbox enabled. Users can sign in manually in this profile. Browser results strip URL credentials, query strings, and fragments. The adapter leaves cookies and authentication data in Chrome.
- Serialize browser commands and close the dedicated context on cancellation to stop pending driver activity. A request already sent to a site can still have taken effect. Browser End and normal desktop shutdown close the driver without retaining an active session.

The optional browser environment uses Playwright Python 1.66.0 and the installed Chrome channel. Playwright-managed Chromium is a documented alternative. No reference project code was imported for this milestone. [Playwright browser contexts](https://playwright.dev/python/docs/api/class-browsercontext) · [Playwright browser launch](https://playwright.dev/python/docs/api/class-browsertype)

## Windows 11 validation

- The combined suite passed 43 tests, with eight opt-in Milestone 4 interactive fixture checks skipped. It included a real Chrome loopback workflow, Windows application and UI Automation checks, offline voice, and live Ollama reasoning.
- The separate headed Chrome run passed all 10 browser tests. It verified a visible page, unique link navigation, tab selection, back navigation, single GET search submission, a PNG, and safe failure on an ambiguous link and HTTP 404. It also verified spoken page reading, a local Ollama summary, a cancelled pending navigation, and persistence of a fixture session after closing and reopening the profile.
- A sandboxed public navigation to `https://example.com/` verified the **Example Domain** page in 2,532 ms.
- The Electron text smoke confirmed the RAM result from the existing command path. Optional browser dependency checks and Python and Electron syntax checks passed.

| Operation | Headed sample |
|---|---:|
| Cold browser startup and local page load | 6,597 ms |
| Visible page read | 23 ms |
| Follow link | 200 ms |
| Verified search submission | 151 ms |
| Screenshot | 130 ms |
| Local page summary | 8,456 ms |

These are individual samples from the headed fixture, excluding voice capture. The site fixture used synthetic content and a test session cookie. Real third-party sign-in, general form submission and chatbot specific actions remain outside this browser slice.

