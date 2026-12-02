// Runs your DeepLabV3 material-segmentation model in the browser (CPU / WebAssembly).
let ort, session, S = 256;
const BASES = ['https://cdn.jsdelivr.net/npm/onnxruntime-web@1.22.0/dist/', 'https://unpkg.com/onnxruntime-web@1.22.0/dist/'];
self.onmessage = async ({data}) => {
  try {
    if (data.init) {
      let base;
      for (const b of BASES) { try { ort = await import(b + 'ort.wasm.min.mjs'); base = b; break; } catch {} }
      if (!ort) throw new Error('Could not load the ONNX runtime');
      ort.env.wasm.wasmPaths = base; ort.env.wasm.numThreads = 1;
      const [model, meta] = await Promise.all([
        fetch(data.init.model).then(r => { if (!r.ok) throw new Error('Segmentation model not found'); return r.arrayBuffer(); }),
        fetch(data.init.names).then(r => { if (!r.ok) throw new Error('Class list not found'); return r.json(); }),
      ]);
      S = meta.size;
      session = await ort.InferenceSession.create(model, {executionProviders: ['wasm']});
      self.postMessage({ready: true, size: S, names: meta.names});
      return;
    }
    const p = data.pixels, n = S * S, x = new Float32Array(3 * n);
    for (let i = 0; i < n; i++) {
      x[i] = (p[4*i] / 255 - .485) / .229;
      x[n + i] = (p[4*i+1] / 255 - .456) / .224;
      x[2*n + i] = (p[4*i+2] / 255 - .406) / .225;
    }
    const out = await session.run({image: new ort.Tensor('float32', x, [1, 3, S, S])});
    const cls = out.classes.data.slice(), conf = out.confidence.data.slice();
    self.postMessage({cls, conf}, [cls.buffer, conf.buffer]);
  } catch (error) { self.postMessage({error: error.message}); }
};
