import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { createConnection } from "node:net";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repositoryRoot = path.resolve(root, "..");
const projectPython = path.join(
  root, "..", ".venv",
  ...(process.platform === "win32" ? ["Scripts", "python.exe"] : ["bin", "python"]),
);
const python = process.env.PYTHON
  || (existsSync(projectPython) ? projectPython : (process.platform === "win32" ? "python" : "python3"));
const apiPort = Number(process.env.ROAD_TEST_API_PORT || 8766);
const children = [];
let stopping = false;

function start(command, args, cwd = root) {
  const child = spawn(command, args, { cwd, stdio: "inherit", env: process.env });
  children.push(child);
  child.on("error", (error) => {
    console.error(`Unable to start ${command}: ${error.message}`);
    stop(1);
  });
  child.on("exit", (code) => {
    if (!stopping && code !== 0) stop(code || 1);
  });
  return child;
}

function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const child of children) {
    if (child.exitCode === null) child.kill();
  }
  process.exit(code);
}

function portIsOpen() {
  return new Promise((resolve) => {
    const socket = createConnection({ host: "127.0.0.1", port: apiPort });
    socket.setTimeout(400);
    socket.once("connect", () => { socket.destroy(); resolve(true); });
    socket.once("error", () => resolve(false));
    socket.once("timeout", () => { socket.destroy(); resolve(false); });
  });
}

async function main() {
  start(python, ["-m", "backend.server"], repositoryRoot);
  for (let attempt = 0; attempt < 32; attempt += 1) {
    if (await portIsOpen()) {
      const viteArgs = [path.join(root, "node_modules", "vite", "bin", "vite.js"), "--host", "127.0.0.1"];
      if (process.env.ROAD_TEST_VITE_PORT) viteArgs.push("--port", process.env.ROAD_TEST_VITE_PORT, "--strictPort");
      start(process.execPath, viteArgs);
      return;
    }
    if (children[0]?.exitCode !== null) {
      console.error("The Road Test Alert API exited before it could start. Review the Python error above.");
      return stop(1);
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  console.error(`The Road Test Alert API did not start on port ${apiPort}; Vite was not started.`);
  stop(1);
}

process.on("SIGINT", () => stop(0));
process.on("SIGTERM", () => stop(0));
main();
