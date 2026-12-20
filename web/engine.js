// Background worker of the online edition: Python, the tax engine and the vault file.
// It answers requests from the page and keeps the encrypted vault in this browser's IndexedDB.
const version = new URL(import.meta.url).searchParams.get('v') || '';
const base = new URL('../', import.meta.url);
const say = (text, done) => postMessage({ type: 'progress', text, done });

// ---- storage: one record, the encrypted vault exactly as the desktop app writes it
function openStore() {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open('taxorax', 1);
    r.onupgradeneeded = () => r.result.createObjectStore('files');
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
    r.onblocked = () => reject(Error('Storage is in use by another tab.'));
  });
}
async function store(mode, work) {
  const db = await openStore();
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction('files', mode, { durability: 'strict' });
      const request = work(tx.objectStore('files'));
      tx.oncomplete = () => resolve(request.result);
      tx.onabort = tx.onerror = () => reject(tx.error || Error('The browser refused to save.'));
    });
  } finally { db.close(); }
}

let bridge, queue = Promise.resolve();

async function begin() {
  let vault = null, storage = true;
  try { vault = (await store('readonly', s => s.get('vault'))) || null; } catch { storage = false; }

  say('Downloading the tax engine…', 0.1);
  const { loadPyodide } = await import(new URL('pyodide/pyodide.mjs', base).href);
  const appZip = fetch(new URL(`app.zip?v=${version}`, base)).then(r => { if (!r.ok) throw Error('The app could not be downloaded.'); return r.arrayBuffer(); });
  const py = await loadPyodide({ indexURL: new URL('pyodide/', base).href });
  say('Loading the document readers…', 0.45);
  const lock = await (await fetch(new URL('pyodide/pyodide-lock.json', base))).json();
  await py.loadPackage(Object.keys(lock.packages), { messageCallback() {} });
  say('Loading the tax rules…', 0.8);
  py.unpackArchive(await appZip, 'zip', { extractDir: '/app' });
  py.runPython("import sys; sys.path.insert(0, '/app')");
  bridge = py.pyimport('bridge');
  await bridge.start(vault ? py.toPy(vault) : undefined);
  say('Ready', 1);
  postMessage({ type: 'ready', storage });
}

const started = begin().catch(error => { postMessage({ type: 'failed', detail: String(error?.message || error) }); throw error; });

async function answer({ id, method, path, query, headers, body }) {
  try {
    await started;
    const result = await bridge.handle(method, path, query, headers, new Uint8Array(body));
    let [status, outHeaders, outBody] = result.toJs();
    result.destroy();
    const change = bridge.vault_change();
    if (change !== undefined && change !== null) {
      const [bytes, isNew] = change.toJs(); change.destroy();
      // Answer only after the browser confirms the save, so "saved" on screen is true.
      try {
        await store('readwrite', s => bytes.length ? s.put(bytes, 'vault') : s.delete('vault'));
        bridge.vault_saved();
        postMessage({ type: 'saved', exists: bytes.length > 0 });
      } catch {
        // Only the request that made the change fails. Reading always works, above all "download backup",
        // which re-encrypts the vault and so looks like a change itself.
        if (isNew && method !== 'GET') {
          status = 507; outHeaders = [['content-type', 'application/json']];
          outBody = new TextEncoder().encode(JSON.stringify({ detail: 'This browser could not save your return (private window, or storage is full). Download an encrypted backup now so you don’t lose it.' }));
        }
      }
    }
    const buffer = outBody.slice().buffer;
    postMessage({ type: 'response', id, status, headers: outHeaders, body: buffer }, [buffer]);
  } catch (error) {
    postMessage({ type: 'response', id, error: String(error?.message || error) });
  }
}

// One request at a time, in order, as the vault expects.
onmessage = event => { queue = queue.then(() => answer(event.data)); };
