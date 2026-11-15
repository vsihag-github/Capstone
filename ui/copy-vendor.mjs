// Copies the vendored browser scripts into the console's static folder (plan step 0). Run: npm run build:vendor
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const target = join(here, "..", "src", "rca", "console", "static", "vendor");
mkdirSync(target, { recursive: true });

const files = [
  ["htmx.org/dist/htmx.min.js", "htmx.min.js"],
  ["htmx-ext-sse/dist/sse.min.js", "htmx-ext-sse.min.js"],
  ["chart.js/dist/chart.umd.js", "chart.umd.js"],
  ["chartjs-plugin-annotation/dist/chartjs-plugin-annotation.min.js", "chartjs-plugin-annotation.min.js"],
];
for (const [from, to] of files) {
  copyFileSync(join(here, "node_modules", from), join(target, to));
  console.log(`copied ${to}`);
}
