const { app, BrowserWindow, ipcMain, session } = require("electron");
const { spawn } = require("node:child_process");
const { randomBytes } = require("node:crypto");
const { createInterface } = require("node:readline");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const root = path.resolve(__dirname, "../..");
const installation = app.isPackaged && require("node:fs").existsSync(path.join(root, "nexus-runtime.json"))
  ? require(path.join(root, "nexus-runtime.json")) : {};
const frontend = path.join(__dirname, "../frontend/index.html");
const frontendUrl = pathToFileURL(frontend).href;
const voiceSmokeFile = process.env.NEXUS_VOICE_SMOKE_WAV;
const voiceSmokeRuns = process.env.NEXUS_VOICE_SMOKE_REPEAT === "1" ? 2 : 1;
app.commandLine.appendSwitch("disable-background-networking");
if (voiceSmokeFile) {
  app.commandLine.appendSwitch("use-fake-device-for-media-stream");
  app.commandLine.appendSwitch("use-file-for-fake-audio-capture", path.resolve(voiceSmokeFile) + "%noloop");
}
const token = randomBytes(32).toString("hex");
let child;
let window;
let pending;
let startup;
let backendReady = false;
let exiting = false;

function startBackend() {
  if (startup) return startup;
  startup = new Promise((resolve, reject) => {
    const python = process.env.NEXUS_PYTHON || path.resolve(root, installation.python || ".venv/Scripts/python.exe");
    const entry = voiceSmokeFile ? [path.join(root, "tests", "offline_backend.py")] : ["-m", "backend.api.main"];
    child = spawn(python, entry, { cwd: root, windowsHide: true, env: {
      ...installation.voice, ...process.env, PYTHONNOUSERSITE: "1", HF_HUB_OFFLINE: "1",
      NEXUS_DESKTOP_PID: String(process.pid),
    } });
    child.stdin.on("error", reject);
    child.stdin.end(token + "\n");
    child.stderr.pipe(process.stderr);
    const timer = setTimeout(() => {
      child.kill();
      reject(new Error("The backend did not start within 45 seconds."));
    }, 45000);
    child.once("error", (error) => { clearTimeout(timer); reject(error); });
    child.once("exit", () => { clearTimeout(timer); reject(new Error("The backend stopped.")); });
    const lines = createInterface({ input: child.stdout });
    lines.once("line", (line) => {
      clearTimeout(timer);
      try {
        const { port } = JSON.parse(line);
        if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("Invalid backend port.");
        backendReady = true;
        lines.on("line", value => {
          try {
            const event = JSON.parse(value);
            if (typeof event.talk === "boolean" && window && !window.isDestroyed()) {
              window.webContents.send("nexus:talk", event.talk);
            }
          } catch { /* Ignore non-event output. */ }
        });
        resolve(port);
      } catch (error) {
        child.kill();
        reject(error);
      }
    });
  });
  startup.catch(() => {});
  return startup;
}

async function backendRequest(route, options = {}) {
  const port = await startBackend();
  const { headers, ...request } = options;
  const response = await fetch(`http://127.0.0.1:${port}${route}`, {
    ...request,
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...headers },
    redirect: "error",
  });
  if (!response.ok && (route.startsWith("/voice/") || route === "/knowledge/documents") &&
      [409, 413, 415, 422, 503].includes(response.status)) {
    return { status: "failed", message: (await response.json()).detail };
  }
  if (!response.ok) throw new Error(`Backend request failed (HTTP ${response.status}).`);
  return response.json();
}

async function runCommand(route, body, timeout, contentType, extraHeaders = {}) {
  if (pending) throw new Error("A command is already running.");
  const controller = new AbortController();
  pending = controller;
  try {
    return await backendRequest(route, {
      method: "POST", body, headers: { "Content-Type": contentType, ...extraHeaders },
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(timeout)]),
    });
  } finally {
    pending = undefined;
  }
}

function verifySender(event) {
  if (!window || event.sender !== window.webContents || event.senderFrame !== window.webContents.mainFrame) {
    throw new Error("Unknown desktop sender.");
  }
}

ipcMain.handle("nexus:health", async (event) => {
  verifySender(event);
  await startBackend();
  return backendRequest("/health", { signal: AbortSignal.timeout(5000) });
});
ipcMain.handle("nexus:command", async (event, command) => {
  verifySender(event);
  if (typeof command !== "string" || !command.trim() || command.length > 256) throw new Error("Invalid command.");
  return runCommand("/commands", JSON.stringify({ command }), 115000, "application/json");
});
ipcMain.handle("nexus:voice-status", async (event) => {
  verifySender(event);
  await startBackend();
  return backendRequest("/voice/status", { signal: AbortSignal.timeout(5000) });
});
function checkAudio(audio) {
  if (!(audio instanceof Uint8Array) || !audio.byteLength || audio.byteLength > 2 * 1024 * 1024) {
    throw new Error("Invalid voice recording.");
  }
}
ipcMain.handle("nexus:voice-command", (event, audio, wake) => {
  verifySender(event);
  checkAudio(audio);
  return runCommand(wake === true ? "/voice/wake-command" : "/voice/commands", audio, 145000, "audio/webm");
});
ipcMain.handle("nexus:voice-wake", (event, audio) => {
  verifySender(event);
  checkAudio(audio);
  return backendRequest("/voice/wake", {
    method: "POST", body: audio, headers: { "Content-Type": "audio/webm" }, signal: AbortSignal.timeout(30000),
  });
});
ipcMain.handle("nexus:index-document", (event, name, content) => {
  verifySender(event);
  if (typeof name !== "string" || name.length > 180 || !(content instanceof Uint8Array) ||
      !content.byteLength || content.byteLength > 8 * 1024 * 1024) throw new Error("Invalid document.");
  return runCommand("/knowledge/documents", content, 85000, "application/octet-stream",
    { "X-Nexus-Document": encodeURIComponent(name) });
});
ipcMain.handle("nexus:cancel", (event) => {
  verifySender(event);
  pending?.abort();
});

async function createWindow() {
  startBackend();
  window = new BrowserWindow({
    width: 1060, height: 760, minWidth: 630, minHeight: 620,
    backgroundColor: "#121615", title: "Nexus AI", autoHideMenuBar: true,
    show: process.env.NEXUS_SMOKE !== "1" && !voiceSmokeFile,
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"), contextIsolation: true,
      nodeIntegration: false, sandbox: true,
    },
  });
  window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  window.webContents.on("will-navigate", (event) => event.preventDefault());
  const ownPage = (contents) => window && contents === window.webContents && contents.getURL() === frontendUrl;
  session.defaultSession.setPermissionCheckHandler((contents, permission, _origin, details) =>
    !!(ownPage(contents) && permission === "media" && details.isMainFrame && details.mediaType === "audio"));
  session.defaultSession.setPermissionRequestHandler((contents, permission, callback, details) =>
    callback(!!(ownPage(contents) && permission === "media" && details.isMainFrame &&
      details.mediaTypes?.length === 1 && details.mediaTypes[0] === "audio")));
  await window.loadFile(frontend);
  await backendRequest("/desktop/start", { method: "POST" });
  if (voiceSmokeFile) {
    try {
      if (process.env.NEXUS_SHORTCUT_SMOKE === "1") {
        const waitPhase = async phase => {
          for (let count = 0; count < 300; count++) {
            const ready = await window.webContents.executeJavaScript(
              `document.querySelector('[data-microphone]:enabled')?.dataset.phase === ${JSON.stringify(phase)}`);
            if (ready) return;
            await new Promise(resolve => setTimeout(resolve, 200));
          }
          throw new Error("Shortcut test timed out during " + phase);
        };
        await waitPhase("idle");
        window.webContents.send("nexus:talk", true);
        await waitPhase("recording");
        await new Promise(resolve => setTimeout(resolve, 3900));
        window.webContents.send("nexus:talk", false);
        await waitPhase("speaking");
        const response = await window.webContents.executeJavaScript("document.querySelector('[data-response]').innerText");
        if (!response.includes("GiB of RAM available")) throw new Error("Unexpected shortcut result");
        console.log("Shortcut IPC recording and playback verified.");
        app.exit(0);
        return;
      }
      const message = await window.webContents.executeJavaScript(`(async () => {
        const waitFor = async (predicate) => {
          for (let i = 0; i < 220; i++) {
            if (predicate()) return;
            await new Promise(resolve => setTimeout(resolve, 250));
          }
          throw new Error(document.body.innerText);
        };
        const microphone = document.querySelector("[data-microphone]");
        await waitFor(() => !microphone.disabled);
        if (${JSON.stringify(process.env.NEXUS_WAKE_SMOKE === "1")}) {
          const wake = document.querySelector("[data-wake]");
          if (wake.dataset.wake !== "off") throw new Error("Wake listening was enabled on launch.");
          let stream;
          const getMedia = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
          navigator.mediaDevices.getUserMedia = async constraints => {
            stream = await getMedia(constraints);
            return stream;
          };
          wake.click();
          await waitFor(() => wake.dataset.wake === "listening");
          const started = performance.now();
          await waitFor(() => microphone.dataset.phase === "speaking");
          if (!document.querySelector("[data-response]")?.innerText.includes("GiB of RAM available")) {
            throw new Error(document.body.innerText);
          }
          const elapsed = Math.round(performance.now() - started);
          window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
          await waitFor(() => microphone.dataset.phase === "idle");
          wake.click();
          await waitFor(() => wake.dataset.wake === "off");
          if (!stream || stream.getTracks().some(track => track.readyState !== "ended")) {
            throw new Error("Disabling wake listening did not release the microphone.");
          }
          return "Wake command reached playback in " + elapsed + " ms. Escape stopped playback and disabling wake released the microphone.";
        }
        const samples = [];
        for (let i = 0; i < ${voiceSmokeRuns}; i++) {
          microphone.dispatchEvent(new KeyboardEvent("keydown", { key: " ", bubbles: true, cancelable: true }));
          await waitFor(() => microphone.dataset.phase === "recording");
          await new Promise(resolve => setTimeout(resolve, 3900));
          const released = performance.now();
          microphone.dispatchEvent(new KeyboardEvent("keyup", { key: " ", bubbles: true, cancelable: true }));
          await waitFor(() => microphone.dataset.phase === "speaking");
          if (!document.querySelector("[data-response]").innerText.includes("GiB of RAM available")) {
            throw new Error(document.body.innerText);
          }
          samples.push(Math.round(performance.now() - released));
          await waitFor(() => microphone.dataset.phase === "idle");
        }
        return samples.join(", ") + " ms from release to playback, audio completed";
      })()`, true);
      console.log("Voice renderer verified:", message);
      app.exit(0);
    } catch (error) {
      console.error(error.message);
      app.exit(1);
    }
    return;
  }
  if (process.env.NEXUS_SMOKE === "1") {
    try {
      const message = await window.webContents.executeJavaScript(`(async () => {
        const waitFor = async (predicate) => {
          for (let i = 0; i < 500; i++) {
            if (predicate()) return;
            await new Promise(resolve => setTimeout(resolve, 100));
          }
          throw new Error(document.body.innerText);
        };
        await waitFor(() => document.body.innerText.includes("Connected"));
        document.querySelector('[data-command="Report available RAM"]').click();
        await waitFor(() => document.body.innerText.includes("GiB of RAM available"));
        const ram = document.querySelector("[data-response]").innerText;
        if (${JSON.stringify(process.env.NEXUS_SMOKE_KNOWLEDGE === "1")}) {
          const picker = document.querySelector('input[type="file"]');
          const selection = new DataTransfer();
          selection.items.add(new File(["Nexus smoke test evidence."], "nexus-smoke.txt"));
          picker.files = selection.files;
          picker.dispatchEvent(new Event("change", { bubbles: true }));
          await waitFor(() => document.querySelector('[data-response]').innerText.includes("document was indexed"));
          return ram + " Document picker verified.";
        }
        return ram;
      })()`);
      console.log("Renderer verified:", message);
      app.exit(0);
    } catch (error) {
      console.error(error.message);
      app.exit(1);
    }
  }
}

app.whenReady().then(createWindow).catch((error) => { console.error(error); app.exit(1); });
app.on("before-quit", (event) => {
  pending?.abort();
  if (exiting || !backendReady || child?.exitCode !== null) return;
  event.preventDefault();
  exiting = true;
  backendRequest("/commands", {
    method: "POST", body: JSON.stringify({ command: "Browser end" }), signal: AbortSignal.timeout(5500),
  }).catch(() => {}).finally(() => app.quit());
});
app.on("will-quit", () => child?.kill());
process.on("exit", () => child?.kill());
app.on("window-all-closed", () => app.quit());

