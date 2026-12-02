"use client";
import { useEffect, useRef, useState } from "react";
import { analyse, waitUntilAwake, type Analysis } from "@/lib/api";
import Results from "./Results";

type Props = { mode: "board" | "single"; title: string; intro: string };

export default function Analyzer({ mode, title, intro }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [awake, setAwake] = useState<boolean | null>(null);
  const [waited, setWaited] = useState(0);
  const waking = useRef<Promise<boolean> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Analysis | null>(null);
  const input = useRef<HTMLInputElement>(null);

  // Free servers sleep: start waking it on page load, so it is warm by the time the user uploads.
  function ensureAwake(): Promise<boolean> {
    if (!waking.current) {
      setAwake(null); setWaited(0);
      waking.current = waitUntilAwake(setWaited).then((ok) => {
        setAwake(ok); if (!ok) waking.current = null; return ok;
      });
    }
    return waking.current;
  }
  useEffect(() => { ensureAwake(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  function pick(f: File | undefined) {
    if (!f) return;
    if (!f.type.startsWith("image/")) { setError("Please choose an image file (JPG, PNG or WebP)."); return; }
    setError(null); setResult(null); setFile(f); setPreview(URL.createObjectURL(f));
  }

  async function run() {
    if (!file) return;
    setBusy(true); setError(null); setResult(null);
    try {
      if (!(await ensureAwake())) {
        setError("The model server did not wake up within 4 minutes. Please try again in a few minutes.");
        return;
      }
      try { setResult(await analyse(file, mode)); }
      catch {
        // it may have fallen asleep again since the page opened: wake it once more and retry
        waking.current = null;
        if (!(await ensureAwake())) throw new Error("the model server is not answering");
        setResult(await analyse(file, mode));
      }
    } catch (e) {
      setError(`Something went wrong: ${(e as Error).message}. Please try again in a minute.`);
    } finally { setBusy(false); }
  }
  const mmss = (t: number) => `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;

  function download() {
    if (!result) return;
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = `fitwell-${mode}-results.json`; a.click();
  }

  return (
    <section style={{ padding: "36px 0" }}>
      <div className="label">Upload</div>
      <h1 style={{ margin: "6px 0 8px" }}>{title}</h1>
      <p style={{ color: "var(--muted)", maxWidth: 680, marginTop: 0 }}>{intro}</p>

      <div className={`drop${over ? " on" : ""}`}
        onClick={() => input.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }}>
        <input ref={input} type="file" accept="image/*" hidden onChange={(e) => pick(e.target.files?.[0])} />
        <strong>{file ? file.name : "Drop an image here, or click to choose"}</strong>
        <div style={{ color: "var(--muted)", fontSize: 14 }}>JPG, PNG or WebP, up to 10 MB</div>
        {preview && <div><img src={preview} alt="Your upload" /></div>}
      </div>

      <div style={{ display: "flex", gap: 12, alignItems: "center", marginTop: 16, flexWrap: "wrap" }}>
        <button className="btn" onClick={run} disabled={!file || busy}>
          {busy ? "Analysing…" : "Find materials"}
        </button>
        {result && <button className="btn light" onClick={download}>Download results (JSON)</button>}
        {awake === null && waited > 0 && (
          <span className="pill soft">Waking up the model server… {mmss(waited)} (usually 1–3 minutes)</span>)}
        {awake === true && !busy && !result && <span className="pill soft">Model server ready</span>}
      </div>

      {busy && <p className="status">{awake === true
        ? "Cutting out samples and searching 3,246 materials. This takes 20 to 60 seconds."
        : "Waiting for the model server to wake up, then your upload starts by itself."}</p>}
      {error && <p className="error">{error}</p>}
      {result && <Results data={result} />}
    </section>
  );
}
