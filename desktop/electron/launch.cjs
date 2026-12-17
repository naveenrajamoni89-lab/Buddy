const { spawn } = require("node:child_process");
const electron = require("electron");
const path = require("node:path");

const env = { ...process.env };
delete env.ELECTRON_RUN_AS_NODE;
if (process.argv.includes("--smoke")) env.NEXUS_SMOKE = "1";
const child = spawn(electron, [path.resolve(__dirname, "..")], { env, stdio: "inherit" });
child.once("error", (error) => { console.error(error); process.exitCode = 1; });
child.once("exit", (code) => { process.exitCode = code ?? 1; });

