'use strict';
// Online edition. There is no server: requests to /api/ are answered by the Python engine in a
// background worker of this same page (engine.js), so nothing a person types leaves the browser.
window.TAXORAX_ONLINE = { storage: true, onSaved: null };
(() => {
  const version = document.currentScript.dataset.version;
  const waiting = new Map();
  let next = 1, worker, opened;
  const ready = new Promise(resolve => { opened = resolve; });
  const el = id => document.getElementById(id);

  function progress(text, done) {
    if (el('boot-text')) el('boot-text').textContent = text;
    if (el('boot-bar')) el('boot-bar').style.width = Math.round(done * 100) + '%';
  }
  function stop(title, text) {
    const main = document.createElement('main'), h = document.createElement('h1'), p = document.createElement('p'), b = document.createElement('button'), q = document.createElement('p'), a = document.createElement('a');
    main.className = 'boot'; h.textContent = title; p.textContent = text;
    b.className = 'btn primary'; b.textContent = 'Try again'; b.onclick = () => location.reload();
    a.href = 'https://github.com/Servzik/TaxoraX/releases/latest'; a.textContent = 'get the desktop version'; a.rel = 'noopener noreferrer';
    q.append('Or ', a, '.');
    main.append(h, p, b, q);
    el('app').replaceChildren(main);
  }

  // Two tabs would each hold their own copy of the vault and overwrite one another, so only one may open.
  const alone = () => !navigator.locks ? Promise.resolve(true) : new Promise(resolve => {
    navigator.locks.request('taxorax-vault', { ifAvailable: true }, lock => { resolve(!!lock); return lock ? new Promise(() => {}) : undefined; });
  });

  async function begin() {
    if (!window.Worker || !window.WebAssembly || !window.indexedDB) return stop('This browser is too old for TaxoraX', 'Update it, or open this page in a recent Chrome, Edge, Firefox or Safari.');
    if (!(await alone())) return stop('TaxoraX is already open in another tab', 'Use that tab, or close it and try again. One tab at a time keeps your saved return safe.');
    const engine = new URL(`static/engine.js?v=${version}`, document.baseURI).href;
    // A worker made from a blob inherits this page's security policy, which allows connections to this site only.
    const blob = URL.createObjectURL(new Blob([`import ${JSON.stringify(engine)};`], { type: 'text/javascript' }));
    worker = new Worker(blob, { type: 'module' });
    worker.onerror = () => stop('TaxoraX could not start', 'Check your internet connection and try again.');
    worker.onmessage = ({ data }) => {
      if (data.type === 'progress') progress(data.text, data.done);
      else if (data.type === 'ready') { window.TAXORAX_ONLINE.storage = data.storage; opened(); }
      else if (data.type === 'failed') stop('TaxoraX could not start', 'Check your internet connection and try again. (' + data.detail.slice(0, 200) + ')');
      else if (data.type === 'saved') window.TAXORAX_ONLINE.onSaved?.(data.exists);
      else if (data.type === 'response') {
        const { resolve, reject } = waiting.get(data.id);
        waiting.delete(data.id);
        if (data.error) reject(Error('Something went wrong in the tax engine. Reload the page and try again.'));
        else resolve(new Response(data.body, { status: data.status, headers: data.headers }));
      }
    };
  }

  const network = window.fetch.bind(window);
  window.fetch = async (input, options = {}) => {
    const address = typeof input === 'string' ? input : input.url;
    if (!address.startsWith('/api/')) return network(input, options);
    const body = options.body === undefined || options.body === null ? new ArrayBuffer(0) : await new Response(options.body).arrayBuffer();
    await ready;
    const [path, query = ''] = address.split('?');
    const id = next++;
    return new Promise((resolve, reject) => {
      waiting.set(id, { resolve, reject });
      worker.postMessage({ id, method: options.method || 'GET', path: decodeURIComponent(path), query, headers: Object.entries(options.headers || {}).map(([k, v]) => [k, String(v)]), body }, [body]);
    });
  };
  begin();
})();
