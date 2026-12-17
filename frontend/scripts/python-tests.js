import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const localPython = path.join(root, ".venv", ...(process.platform === "win32" ? ["Scripts", "python.exe"] : ["bin", "python"]));
const python = process.env.PYTHON || (existsSync(localPython) ? localPython : process.platform === "win32" ? "python" : "python3");
const result = spawnSync(python, ["-m", "unittest", "discover", "-s", "tests", "-v"], { cwd: root, stdio: "inherit" });
if (result.error) console.error(result.error.message);
process.exit(result.status ?? 1);
