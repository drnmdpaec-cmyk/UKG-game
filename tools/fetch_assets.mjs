/* Downloads teaching pictures for Pip's Magic Classroom.
 *   cartoon/  -> Twemoji SVG  (CC-BY 4.0, scalable)            one per A-Z, shape, count object
 *   photo/    -> Wikimedia Commons thumbnail (CC / public domain)
 * Writes assets/manifest.json + assets/ATTRIBUTIONS.md.
 * No npm deps — uses Node's global fetch. Run:  node tools/fetch_assets.mjs
 */
import { mkdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const ASSETS = join(ROOT, "assets");
const UA = "PipClassroom/1.0 (UKG educational game; contact dr.nmd.paec@gmail.com)";
const TW = (hex) => `https://cdn.jsdelivr.net/gh/twitter/twemoji@14.0.2/assets/svg/${hex}.svg`;

// key, word, twemoji-hex, wikimedia photo query
const LETTERS = [
  ["A","Apple","1f34e","apple fruit red"], ["B","Ball","26bd","soccer ball"],
  ["C","Cat","1f431","cat kitten"], ["D","Dog","1f436","dog puppy"],
  ["E","Elephant","1f418","elephant animal"], ["F","Fish","1f41f","fish animal"],
  ["G","Goat","1f410","goat animal"], ["H","Hat","1f3a9","top hat"],
  ["I","Igloo","1f6d6","igloo snow"], ["J","Jug","1f3fa","jug pitcher"],
  ["K","Kite","1fa81","kite flying sky"], ["L","Lion","1f981","lion animal"],
  ["M","Monkey","1f435","monkey animal"], ["N","Nest","1faba","bird nest eggs"],
  ["O","Orange","1f34a","orange fruit"], ["P","Parrot","1f99c","parrot bird"],
  ["Q","Queen","1f451","queen crown"], ["R","Rabbit","1f430","rabbit bunny"],
  ["S","Sun","2600","sun sky"], ["T","Tiger","1f42f","tiger animal"],
  ["U","Umbrella","2614","umbrella"], ["V","Van","1f690","van vehicle"],
  ["W","Watch","231a","wristwatch"], ["X","Xylophone","1f3b5","xylophone instrument"],
  ["Y","Yak","1f402","yak animal"], ["Z","Zebra","1f993","zebra animal"],
];
const SHAPES = [
  ["circle","Circle","1f535","circle shape geometry"],
  ["square","Square","1f7e6","square shape geometry"],
  ["triangle","Triangle","1f53a","triangle shape geometry"],
  ["star","Star","2b50","star shape yellow"],
  ["heart","Heart","2764","heart shape red"],
];
const COUNT = ["count","Apple","1f34e","red apple fruit"]; // object tiled for counting 1-20

async function getBuf(url, headers = {}) {
  const r = await fetch(url, { headers: { "User-Agent": UA, ...headers } });
  if (!r.ok) throw new Error(`HTTP ${r.status} for ${url}`);
  return Buffer.from(await r.arrayBuffer());
}

async function wikiPhoto(query) {
  const api = "https://commons.wikimedia.org/w/api.php?" + new URLSearchParams({
    action: "query", format: "json", generator: "search",
    gsrsearch: `${query} filetype:bitmap`, gsrnamespace: "6", gsrlimit: "8",
    prop: "imageinfo", iiprop: "url|extmetadata", iiurlwidth: "640",
  });
  const j = await (await fetch(api, { headers: { "User-Agent": UA } })).json();
  const pages = j?.query?.pages;
  if (!pages) return null;
  const arr = Object.values(pages).sort((a, b) => (a.index || 0) - (b.index || 0));
  for (const p of arr) {
    const ii = p.imageinfo?.[0];
    const url = ii?.thumburl || ii?.url;
    if (!url || !/\.(jpe?g|png)$/i.test(url.split("?")[0])) continue;
    const md = ii.extmetadata || {};
    const strip = (s) => (s || "").replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim();
    return { url, ext: /\.png$/i.test(url.split("?")[0]) ? "png" : "jpg",
      page: ii.descriptionurl || "", title: p.title || "",
      license: strip(md.LicenseShortName?.value) || "see source",
      artist: strip(md.Artist?.value) || "Wikimedia Commons" };
  }
  return null;
}

async function processOne(item, group, manifest, credits, fails) {
  const [key, word, hex, query] = item;
  // cartoon (twemoji svg)
  let cartoon = null;
  try {
    const svg = await getBuf(TW(hex));
    await writeFile(join(ASSETS, "cartoon", `${key}.svg`), svg);
    cartoon = `cartoon/${key}.svg`;
  } catch (e) { fails.push(`cartoon ${key}: ${e.message}`); }
  // photo (wikimedia)
  let photo = null;
  try {
    const ph = await wikiPhoto(query);
    if (ph) {
      const buf = await getBuf(ph.url);
      await writeFile(join(ASSETS, "photo", `${key}.${ph.ext}`), buf);
      photo = `photo/${key}.${ph.ext}`;
      credits.push(`- **${word}** (${key}): ${ph.title} — ${ph.license} — ${ph.artist} — ${ph.page}`);
    } else fails.push(`photo ${key}: no result for "${query}"`);
  } catch (e) { fails.push(`photo ${key}: ${e.message}`); }
  manifest[group][key] = { word, cartoon, photo };
  console.log(`${key.padEnd(8)} cartoon:${cartoon ? "ok " : "-- "} photo:${photo ? "ok" : "--"}`);
}

const NUMBER_WORDS = ["zero","one","two","three","four","five","six","seven","eight","nine","ten",
  "eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen","eighteen","nineteen","twenty"];

(async () => {
  await mkdir(join(ASSETS, "cartoon"), { recursive: true });
  await mkdir(join(ASSETS, "photo"), { recursive: true });
  const manifest = { letters: {}, shapes: {}, count: {}, numberWords: NUMBER_WORDS };
  const credits = [], fails = [];
  // sequential to stay polite to Wikimedia (no rate-limit trouble)
  for (const it of LETTERS) await processOne(it, "letters", manifest, credits, fails);
  for (const it of SHAPES) await processOne(it, "shapes", manifest, credits, fails);
  await processOne(COUNT, "count", manifest, credits, fails);
  manifest.count = { ...manifest.count.count }; // flatten {count:{...}} -> {...}

  await writeFile(join(ASSETS, "manifest.json"), JSON.stringify(manifest, null, 2));
  await writeFile(join(ASSETS, "ATTRIBUTIONS.md"),
    `# Picture credits\n\n## Cartoons\nAll cartoon icons are **Twemoji** by Twitter, licensed **CC-BY 4.0** ` +
    `(https://github.com/twitter/twemoji).\n\n## Photographs (Wikimedia Commons)\n${credits.join("\n")}\n`);

  console.log(`\nDone. ${credits.length} photos credited.`);
  if (fails.length) { console.log("\nMISSING / FALLBACKS:"); fails.forEach((f) => console.log("  " + f)); }
})().catch((e) => { console.error("FATAL", e); process.exit(1); });
