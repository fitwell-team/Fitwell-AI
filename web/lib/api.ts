import { Client } from "@gradio/client";

/** Hugging Face Space that runs the Fitwell model, as "username/space-name" */
export const MODEL_SPACE = process.env.NEXT_PUBLIC_MODEL_SPACE || "HetaKalyani/fitwell-model-server";

export type Passport = {
  name: string; category: string; tags: string; source: string; link: string;
  license: string; physical_size: string; description: string;
};
/** thumb is a small image as a data: URL, ready for <img src> */
export type Match = { lib_index: number; score: number; category: string; thumb: string; passport: Passport };
export type Sample = { box: [number, number, number, number]; image: string };
export type Material = {
  type: string; flagged: boolean; label: string;
  material_confidence: number; type_agreement: number;
  samples: Sample[]; matches: Match[];
};
export type Analysis = { mode: "board" | "single"; width: number; height: number; materials: Material[] };

/** Shrink big photos in the browser before upload (faster, and the server uses 1024 px anyway). */
async function shrink(file: File, max = 1600): Promise<Blob> {
  const bmp = await createImageBitmap(file);
  const s = Math.min(1, max / Math.max(bmp.width, bmp.height));
  if (s === 1 && file.size < 3_000_000) return file;
  const c = document.createElement("canvas");
  c.width = Math.round(bmp.width * s); c.height = Math.round(bmp.height * s);
  c.getContext("2d")!.drawImage(bmp, 0, 0, c.width, c.height);
  return await new Promise<Blob>((ok) => c.toBlob((b) => ok(b!), "image/jpeg", 0.9));
}

/** On localhost go through this server's /hf-space proxy (next.config.mjs): Gradio 5 blocks
 *  localhost pages from calling an online Space directly. Online, call the Space itself. */
function spaceAddress(): string {
  const local = typeof window !== "undefined" && /^(localhost|127\.0\.0\.1|\[::1\])$/.test(window.location.hostname);
  return local ? `${window.location.origin}/hf-space` : MODEL_SPACE;
}

let clientPromise: Promise<Client> | null = null;
function client() {
  if (!clientPromise) {
    clientPromise = Client.connect(spaceAddress());
    // a failed connection (Space asleep or starting) must not be reused: the next try connects again
    clientPromise.catch(() => { clientPromise = null; });
  }
  return clientPromise;
}

export async function analyse(file: File, mode: "board" | "single"): Promise<Analysis> {
  const c = await client();
  const res = await c.predict("/analyze", { image: await shrink(file), mode });
  const out = (res.data as unknown[])[0];
  return (typeof out === "string" ? JSON.parse(out) : out) as Analysis;
}

/** Connecting also wakes a sleeping Space. */
export async function wake(): Promise<boolean> {
  try { await client(); return true; } catch { clientPromise = null; return false; }
}

/** "HetaKalyani/fitwell-model-server" -> "https://hetakalyani-fitwell-model-server.hf.space" */
const SPACE_URL = `https://${MODEL_SPACE.toLowerCase().replace(/[/_.]/g, "-")}.hf.space/`;

/** Open the Space's own address, as a visitor would: Hugging Face restarts a sleeping Space on a visit.
 *  The answer can't be read from here (other site) and isn't needed. */
function nudge() {
  try {
    fetch(SPACE_URL, { mode: "no-cors", cache: "no-store" }).catch(() => { /* asleep or starting: fine */ });
  } catch { /* very old browser: connecting below still wakes it on most Spaces */ }
}

/** Wake the Space and wait until it answers, up to `maxMs`. onTick(seconds) drives a timer on the page.
 *  Free ZeroGPU Spaces sleep after a while unused; waking takes about 1-3 minutes. */
export async function waitUntilAwake(onTick?: (s: number) => void, maxMs = 240_000): Promise<boolean> {
  const start = Date.now();
  let lastNudge = 0;
  while (Date.now() - start < maxMs) {
    if (Date.now() - lastNudge > 30_000) { nudge(); lastNudge = Date.now(); }
    if (await wake()) return true;
    onTick?.(Math.round((Date.now() - start) / 1000));
    await new Promise((r) => setTimeout(r, 8_000));
  }
  return false;
}

/** "['wood', 'oak']" (as stored in the MatSynth metadata) -> ["wood", "oak"] */
export function parseTags(t: string): string[] {
  if (!t) return [];
  return t.replace(/^\[|\]$/g, "").split(",").map((s) => s.trim().replace(/^'|'$/g, "")).filter(Boolean);
}

/** "ambientcg" -> "ambientCG, a free texture library" (shown instead of a link out of the site) */
const SOURCES: Record<string, string> = {
  ambientcg: "ambientCG", polyhaven: "Poly Haven", sharetextures: "ShareTextures", texturecan: "TextureCan",
  cgbookcase: "cgbookcase", gpuopen: "AMD GPUOpen", "3dtextures": "3DTextures",
};
export function sourceText(s: string): string {
  if (!s) return "Not given";
  const name = SOURCES[s.toLowerCase().replace(/[^a-z0-9]/g, "")] ?? s;
  return `${name}, a free texture library`;
}

export function sizeText(v: string): string {
  const n = parseFloat(v);
  return Number.isFinite(n) ? `${n} cm sample width` : "Not given";
}
