const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

if (process.platform !== "win32") throw new Error("Build on Windows.");
const project = path.resolve(__dirname, "..");
const python = path.resolve(process.env.NEXUS_PYTHON || path.join(project, ".venv/Scripts/python.exe"));
const check = spawnSync(python, ["-c", "import backend.api.main"], { cwd: project, stdio: "inherit" });
if (check.status !== 0) throw new Error("Select a working Nexus Python installation.");
const releases = path.join(project, "release");
fs.mkdirSync(releases, { recursive: true });
const output = fs.mkdtempSync(path.join(releases, "Nexus-"));
fs.cpSync(path.join(__dirname, "node_modules/electron/dist"), output, { recursive: true });
const resources = path.join(output, "resources");
const app = path.join(resources, "app");
fs.mkdirSync(app);
for (const file of ["package.json", "electron/main.cjs", "electron/preload.cjs", "frontend/index.html",
  "frontend/styles.css", "frontend/dist/app.js"]) {
  fs.cpSync(path.join(__dirname, file), path.join(app, file));
}
for (const name of ["backend", "windows-native", "THIRD_PARTY_NOTICES.md"]) {
  fs.cpSync(path.join(project, name), path.join(resources, name), {
    recursive: true, filter: source => path.basename(source) !== "__pycache__",
  });
}
const voice = {
  NEXUS_WHISPER_DIR: path.join(project, fs.existsSync(path.join(project, "models/whisper-base.en/model.bin"))
    ? "models/whisper-base.en" : "models/whisper-tiny.en"),
  NEXUS_PIPER_MODEL: path.join(project, "models/piper-lessac/en_US-lessac-medium.onnx"),
};
fs.writeFileSync(path.join(resources, "nexus-runtime.json"), JSON.stringify({ python, voice }, null, 2));
if (process.argv.includes("--portable")) {
  const result = spawnSync(python, [path.join(__dirname, "portable-runtime.py"), resources], { stdio: "inherit" });
  if (result.status !== 0) throw new Error("Portable runtime assembly failed.");
}
fs.renameSync(path.join(output, "electron.exe"), path.join(output, "Nexus AI.exe"));
console.log(path.join(output, "Nexus AI.exe"));
