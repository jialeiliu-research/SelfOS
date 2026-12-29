import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const destination = path.resolve(root, "../src/selfos/resources/react");
await fs.mkdir(destination, { recursive: true });
const assets = (await fs.readdir(root + "/dist/assets")).filter((name) =>
  /^[A-Za-z0-9_-]+\.(js|css)$/.test(name),
);
if (!assets.length) throw Error("Frontend assets missing");
await fs.mkdir(destination + "/assets", { recursive: true });
let previous = [];
try {
  previous = JSON.parse(
    await fs.readFile(destination + "/manifest.json", "utf8"),
  ).assets;
} catch {}
for (const name of previous) {
  if (/^assets\/[A-Za-z0-9_-]+\.(js|css)$/.test(name))
    await fs.rm(destination + "/" + name, { force: true });
}
for (const name of assets)
  await fs.copyFile(
    root + "/dist/assets/" + name,
    destination + "/assets/" + name,
  );
await fs.copyFile(root + "/dist/index.html", destination + "/index.html");
await fs.writeFile(
  destination + "/manifest.json",
  JSON.stringify({ assets: assets.map((name) => "assets/" + name) }, null, 2) +
    "\n",
);
console.log("Packaged React assets: " + assets.length);
