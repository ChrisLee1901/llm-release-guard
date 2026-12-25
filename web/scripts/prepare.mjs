// Puts the self-hosted Python runtime, this repo's wheel and the licences into public/ (all gitignored).
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { copyFileSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const web = fileURLToPath(new URL("..", import.meta.url));
const root = join(web, "..");
const pub = join(web, "public");

// Pyodide 314.0.8. The npm package and the GitHub release (pyodide-core) gave these same hashes on 2026-12-25.
const PYODIDE = {
  "pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972",
  "pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329",
  "python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28",
  "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
};

function fresh(name) {
  const folder = join(pub, name);
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder, { recursive: true });
  return folder;
}

const pyodide = fresh("pyodide");
for (const [name, want] of Object.entries(PYODIDE)) {
  const data = readFileSync(join(web, "node_modules", "pyodide", name));
  const got = createHash("sha256").update(data).digest("hex");
  if (got !== want) throw new Error(`pyodide/${name}: SHA-256 ${got}, expected ${want}`);
  writeFileSync(join(pyodide, name), data);
}

const py = fresh("py");
const tmp = mkdtempSync(join(tmpdir(), "lrg-wheel-"));
try {
  execFileSync("uv", ["build", "--wheel", "--out-dir", tmp], { cwd: root, stdio: ["ignore", "inherit", "inherit"] });
  const wheel = readdirSync(tmp).find((name) => name.endsWith(".whl"));
  if (!wheel) throw new Error("uv build made no wheel");
  copyFileSync(join(tmp, wheel), join(py, "lrg.whl"));
} finally {
  rmSync(tmp, { recursive: true, force: true });
}

const licences = fresh("licences");
for (const font of ["archivo", "jetbrains-mono"]) {
  copyFileSync(join(web, "node_modules", "@fontsource-variable", font, "LICENSE"), join(licences, `${font}.txt`));
}
