# Nexus AI

Nexus AI is a local Windows desktop command assistant. This foundation supports launching Chrome, Notepad, Calculator and VS Code, capturing a screenshot, identifying visible applications, reporting available RAM and sampling system resources.

For voice, hold **Hold to talk**, speak one command, then release. You can also focus the button and hold Space. Nexus shows the recognized words in Activity and plays the spoken result. Try “How much RAM is available?” or “Which applications are running?”

Select **Enable wake word** to use hands-free voice in the open desktop app. Say “Hey Nexus, how much RAM is available?” or say “Hey Nexus,” wait for **Say your command now**, and speak within seven seconds. During playback, say “Hey Nexus” to stop the response, then give the next command after the prompt. You can also press Escape, select **Stop speech**, or start push-to-talk to interrupt playback. Wake listening is off each time Nexus starts. **Disable wake word** releases the wake microphone. It uses the existing offline voice setup. [Milestone 8 report](analysis/MILESTONE_8_REPORT.md)

To interact with an application, type or say **Open Notepad and write Hello, how are you?** or **Open Chrome and search for the latest AI news.** The Notepad workflow requires a blank editor. The search workflow opens a separate Chrome window using a profile under the Nexus data directory and needs access to Google for public results. Keep the Chrome window in focus during submission.

## Local reasoning

The desktop starts with **Screen context on**. While enabled, Nexus tracks the foreground window locally and remembers the last external window while its own command box is focused. Select **Screen context on** to turn that tracking off. For Windows controls, use Space + V over the target and say “List buttons” or “Click Next”. Nexus checks accessible controls on request and asks for a clearer target if more than one matches.

In the Nexus browser try “Search YouTube for All the Stars”, then “Play that first song”, “Click the History link”, or “Would you mind closing this tab for me?” The numbered video command uses the current YouTube results. For some unfamiliar phrasings, an available local reasoning model can suggest a command for you to confirm.

With Ollama running, start a text or voice request with **Ask**, **Explain**, or **Summarize**. Say **Analyze system status** to review measured CPU, RAM, and disk values and get a suggested follow-up. Nexus routes recognized Windows commands directly to their verified tools. The reasoning model returns an answer and has no tool access.

Start Ollama on loopback with cloud features disabled, then provision the model once. If Ollama is already running, restart it with that configuration before testing.

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
ollama serve
```

In another terminal, run `ollama pull qwen2.5:0.5b`. The download requires a connection. Once provisioned, requests use the installed local model. Optional backend environment settings are `NEXUS_OLLAMA_MODEL`, `NEXUS_OLLAMA_PORT`, and `NEXUS_OLLAMA_CONTEXT`. The default context is 1,536 tokens. The authenticated local `GET /models` endpoint reports installed and loaded models.

## Run on Windows

### Packaged desktop launch

For a portable Windows x64 release, install all three optional requirements files into the build environment and provision the voice models. From the repository root, set `NEXUS_PYTHON` to that environment's Python executable and run `./desktop/build-portable.ps1`. The output directory contains `Nexus-Windows-x64.zip` and `install-nexus.ps1`. Keep them together and run the installer from PowerShell. It installs for the current user and creates a Start menu shortcut. You can also extract the ZIP and launch **Nexus AI.exe** directly.

The portable release bundles Python, the backend packages, and the offline voice models. Browser automation uses installed Chrome or a separately provisioned Playwright browser. Local reasoning and semantic document search use a separately installed Ollama and its models. The installer requires a fresh destination. The build is unsigned.

From `desktop`, run `npm run package:windows` after installing desktop dependencies and setting up the backend. The command creates a fresh folder under `release` and prints the path to **Nexus AI.exe**. Keep the executable with its adjacent files. This machine-local build records the installed Python environment and voice model locations. Set `NEXUS_PYTHON` before building to choose an environment with your optional features installed. Deployment on another PC requires provisioning its Python dependencies and model paths. The executable is supplied without a Nexus publisher signature.

### Development launch

Use Windows 11, Python 3.13 x64 and Node.js 24. Chrome and VS Code are discovered through Windows App Paths and standard install roots.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location desktop
npm ci
npm start
```

Set `NEXUS_PYTHON` to the absolute path of another Python environment when needed. The desktop starts the authenticated backend on an ephemeral loopback port. Activity and screenshots default to `%LOCALAPPDATA%\Nexus AI`. Set `NEXUS_DATA_DIR` to change that directory.

## Local memory and documents

Type or say `Remember The weekly review is on Thursday`, then use **Saved notes** to see the note ID. Use `Update note 1 to The weekly review is on Friday` or `Forget note 1`, replacing `1` with the ID shown. Notes are saved across restarts and are retrieved explicitly with `Show notes`.

Use **Index a document** to select one file. Plain text, Markdown, CSV, JSON and supported source files work with the base installation. Install `requirements-knowledge.txt` into the backend environment for text-based PDFs and DOCX. Files can be up to 8 MiB with up to 120,000 extracted characters. PDFs can have up to 80 pages. Scanned PDFs need OCR before indexing.

- `List documents` shows document IDs.
- `Find documents weekly review` returns matching passages.
- `Ask documents when is the weekly review?` answers from retrieved passages with source references. The excerpts are shown if the local answer is unavailable.
- `Summarize document 1` summarizes the opening indexed excerpts.
- `Remove document 1` clears the indexed content for that ID. The source file stays in its original location.

Notes and extracted passages live in `knowledge.sqlite3` in the Nexus data directory. Keyword search works without Ollama. Run `ollama pull nomic-embed-text` once to enable optional semantic retrieval for new uploads. Re-select an unchanged document to add embeddings to its existing index entry. Document answers use the configured local reasoning model. [Milestone 7 report](analysis/MILESTONE_7_REPORT.md)

Set `NEXUS_TEST_KNOWLEDGE_OFFLINE=1` to block non-loopback Python networking in backend integration tests. Set `NEXUS_TEST_KNOWLEDGE_MODEL=1` to require live embeddings and cited answers in the document integration test after provisioning both local models.

### Enable voice

From the project root, install the optional packages and provision the model files once. Restart the desktop after setup. Package and model provisioning use internet access, and recognition and synthesis subsequently run from local files.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-voice.txt
.\.venv\Scripts\python.exe models/provision_voice.py
```

Select the desired default input and output devices in Windows Sound settings. Windows microphone privacy settings must allow desktop applications to use the device. The supplied model and voice are English. See the [model setup](models/README.md) for custom paths.

## Submit a command from a script

```powershell
$token = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$token | .\.venv\Scripts\python.exe -m backend.api.main
```

In a separate shell, set `$token` to the same value and `$port` to the value emitted by the backend. Stop the backend with Ctrl+C when finished.

```powershell
Invoke-RestMethod "http://127.0.0.1:$port/commands" -Method Post `
  -Headers @{ Authorization = "Bearer $token" } -ContentType 'application/json' `
  -Body '{"command":"Report available RAM"}'
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests -q
$env:NEXUS_TEST_DESKTOP = '1'
.\.venv\Scripts\python.exe -m pytest tests -q -s
```

The opt-in suite launches the four applications and captures the interactive desktop into a temporary directory. Use an unlocked desktop. The test removes its screenshot after verification. See [integration interfaces](docs/INTEGRATION.md) and the [implementation report](analysis/MILESTONE_2_REPORT.md).

To run the live voice tests with provisioned models, set `$env:NEXUS_TEST_VOICE = '1'` before running pytest. The suite generates spoken fixtures using Windows SAPI and starts the backend with non-loopback Python connections blocked. The [voice validation report](analysis/MILESTONE_3_REPORT.md) records the microphone fixture and latency results.

Set `$env:NEXUS_TEST_UIA = '1'` to run the Windows UI Automation tests. These open a WPF fixture, Notepad and a dedicated Chrome test profile. The Chrome test submits to a loopback results page. [Milestone 4 report](analysis/MILESTONE_4_REPORT.md)

Set `$env:NEXUS_TEST_OLLAMA = '1'` to include a real Ollama warm/cold reasoning test. [Milestone 5 report](analysis/MILESTONE_5_REPORT.md)

## Browser controls

Install Playwright with the project environment. Nexus defaults to installed Google Chrome on Windows. To use Playwright-managed Chromium, run the Playwright Chromium install command below and set `NEXUS_BROWSER_CHANNEL=chromium` before starting Nexus.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-browser.txt
# Optional Playwright-managed Chromium
.\.venv\Scripts\python.exe -m playwright install chromium
```

| Goal | Command to type or say |
|---|---|
| Open a site or search | `Browser open https://example.com` or `Browser search for local AI news` |
| Manage tabs | `Browser new tab https://example.org`, `Browser tabs`, `Browser switch to tab 2`, `Browser close tab` |
| Read or navigate | `Browser read`, `Browser links`, `Browser follow More information`, `Browser back` |
| Use a supported page search field | `Browser fill search with Nexus`, then `Browser submit search` |
| Capture or summarize | `Browser screenshot` or `Browser summarize` |
| Close the session | `Browser end` |

Use a full HTTP or HTTPS address for open and new-tab commands. Link labels must match one visible link. Page search forms require one named search field and a same-origin GET destination. Page summaries use the configured local Ollama model.

The browser opens with its own profile under the Nexus data directory. Sign in manually in that window when needed. Use `Browser tabs` and `Browser switch to tab N` to select the tab Nexus acts on. Existing “Open Chrome and search for …” requests still use the Windows UI Automation workflow.

Set `NEXUS_TEST_BROWSER=1` to enable the live loopback-site tests. Add `NEXUS_TEST_BROWSER_HEADED=1` to run them in a visible browser. With the voice and Ollama test flags also enabled, the suite checks both spoken page reading and local summarization. [Milestone 6 report](analysis/MILESTONE_6_REPORT.md)

