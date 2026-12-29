// The frontend's API types and client functions come from the backend's OpenAPI document.
//
//   node scripts/api-types.mjs generate   rewrite openapi.json from the backend (needs uv), src/api-schema/ and
//                                         src/api-client/
//   node scripts/api-types.mjs check      fail when either directory is not what openapi.json generates
//
// `generate` runs the backend with `uv run --frozen`, so it never rewrites backend/uv.lock.
// `check` needs no Python, so `pnpm typecheck` can run it anywhere. The backend tests fail when openapi.json
// no longer matches the application, so the two checks together catch a stale type in either place.
// Orval (see `orval.config.mjs`) always writes to a scratch directory; `generate` replaces the committed files
// only after it succeeded, which also drops the file of a schema or operation that left the API.
import { spawnSync } from "node:child_process";
import {
  cpSync,
  existsSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { tagFiles } from "./api-client-filter.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const source = join(root, "src");
const snapshot = join(root, "openapi.json");
const directories = ["api-schema", "api-client"];

function run(command, args, options = {}) {
  const result = spawnSync(command, args, { stdio: "inherit", cwd: root, ...options });
  if (result.status !== 0) throw new Error(`${command} ${args.join(" ")} failed.`);
}

function generate(output) {
  run("pnpm", ["exec", "orval", "--config", "orval.config.mjs"], {
    env: { ...process.env, API_OUTPUT_DIR: output },
  });
  for (const [name, text] of tagFiles(JSON.parse(readFileSync(snapshot, "utf8")))) {
    writeFileSync(join(output, "api-client", name), text);
  }
  for (const directory of directories) {
    if (read(join(output, directory)).size === 0) throw new Error(`Orval wrote no ${directory}/.`);
  }
}

// Relative file name -> contents, so two directories compare without caring how they were written.
function read(directory) {
  const files = new Map();
  if (existsSync(directory)) {
    for (const entry of readdirSync(directory, { recursive: true, withFileTypes: true })) {
      if (!entry.isFile()) continue;
      const file = join(entry.parentPath, entry.name);
      files.set(relative(directory, file), readFileSync(file, "utf8"));
    }
  }
  return files;
}

function same(a, b) {
  return a.size === b.size && [...a].every(([name, text]) => b.get(name) === text);
}

const mode = process.argv[2];
if (mode !== "generate" && mode !== "check") {
  process.stderr.write("Usage: node scripts/api-types.mjs generate|check\n");
  process.exit(2);
}

const scratch = mkdtempSync(join(tmpdir(), "api-types-"));
const previousSnapshot = readFileSync(snapshot);
try {
  if (mode === "generate") {
    run("uv", ["run", "--frozen", "--project", "../backend", "python", "-m", "app.openapi_export"]);
    try {
      generate(scratch);
    } catch (error) {
      writeFileSync(snapshot, previousSnapshot);
      throw error;
    }
    for (const directory of directories) {
      rmSync(join(source, directory), { recursive: true, force: true });
      cpSync(join(scratch, directory), join(source, directory), { recursive: true });
    }
  } else {
    generate(scratch);
    const stale = directories.filter(
      (directory) => !same(read(join(scratch, directory)), read(join(source, directory))),
    );
    if (stale.length > 0) {
      const names = stale.map((directory) => `src/${directory}/`).join(" and ");
      throw new Error(`Stale: ${names}. Run \`pnpm api:generate\` and commit the result.`);
    }
  }
} catch (error) {
  process.stderr.write(`${error.message}\n`);
  process.exitCode = 1;
} finally {
  rmSync(scratch, { recursive: true, force: true });
}
