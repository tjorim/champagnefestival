// Regenerates public/robots.txt from the template in scripts/seo-templates/, substituting
// %VITE_PUBLIC_URL% the same way index.html's own placeholder is filled in by Vite. Keeps it
// pointed at the real deployed host instead of a hardcoded domain that drifts from it — see
// AGENTS.md for the production URL and .env.production for VITE_PUBLIC_URL. The sitemap is not
// a static file: the backend generates /sitemap.xml from its public page registry
// (docs/decisions/992-live-public-render.md).
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { loadEnv } from "vite";

const frontendDir = dirname(dirname(fileURLToPath(import.meta.url)));
// Hardcoded, not derived from NODE_ENV: the "vite build" step in the same
// pnpm build pipeline always resolves its own mode to "production" (Vite's
// default for the build command, independent of NODE_ENV) since it's never
// called with --mode. Deriving this script's mode from NODE_ENV instead risked
// the two steps disagreeing — e.g. baking http://localhost:5173 into
// robots.txt/sitemap.xml while vite build still produced a production bundle.
const mode = "production";
const env = loadEnv(mode, frontendDir, "VITE_");
const publicUrl = env.VITE_PUBLIC_URL;

if (!publicUrl) {
  throw new Error(`VITE_PUBLIC_URL is not set for mode "${mode}" — cannot generate SEO files`);
}

const files = [{ template: "robots.txt.template", output: "robots.txt" }];

for (const { template, output } of files) {
  const templatePath = join(frontendDir, "scripts", "seo-templates", template);
  const outputPath = join(frontendDir, "public", output);
  const rendered = readFileSync(templatePath, "utf8").replaceAll("%VITE_PUBLIC_URL%", publicUrl);
  writeFileSync(outputPath, rendered);
  // oxlint-disable-next-line no-console -- CLI script output
  console.log(`Generated public/${output} -> ${publicUrl}`);
}
