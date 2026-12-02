// Preview-only: namespace every Storage key so this page never reads, writes or clears live 楷芯 keys.
// Live keys stay unprefixed (kx_save_v2, …). Preview always uses PREFIX + key (preview_kx_save_v2, …).
(function () {
  const PREFIX = window.KX_STORAGE_PREFIX;
  if (!PREFIX) throw new Error('KX_STORAGE_PREFIX missing');

  function wrap(raw) {
    function ours() {
      const keys = [];
      for (let i = 0; i < raw.length; i++) {
        const k = raw.key(i);
        if (k && k.startsWith(PREFIX)) keys.push(k);
      }
      return keys;
    }
    function bare(k) { return k.startsWith(PREFIX) ? k.slice(PREFIX.length) : k; }
    const api = {
      getItem(k) {
        if (k == null) return raw.getItem(k);
        return raw.getItem(PREFIX + String(k));
      },
      setItem(k, v) { raw.setItem(PREFIX + String(k), String(v)); },
      removeItem(k) { raw.removeItem(PREFIX + String(k)); },
      clear() { ours().forEach(k => raw.removeItem(k)); },
      key(i) {
        const ks = ours();
        return (i >= 0 && i < ks.length) ? bare(ks[i]) : null;
      },
      get length() { return ours().length; }
    };
    return new Proxy(api, {
      get(t, p) {
        if (p === 'length') return t.length;
        if (p in t) {
          const v = t[p];
          return typeof v === 'function' ? v.bind(t) : v;
        }
        if (typeof p === 'symbol') return undefined;
        return t.getItem(p);
      },
      set(t, p, v) {
        if (p === 'length' || typeof p === 'symbol') return false;
        t.setItem(p, v);
        return true;
      },
      has(t, p) {
        if (p === 'length' || p in t) return true;
        return t.getItem(p) != null;
      },
      deleteProperty(t, p) { t.removeItem(p); return true; },
      ownKeys() { return ours().map(bare); },
      getOwnPropertyDescriptor(t, p) {
        if (p === 'length') return { configurable: true, enumerable: false, value: t.length };
        if (p in t && p !== 'length') return { configurable: true, enumerable: false, value: t[p] };
        const v = t.getItem(p);
        if (v == null) return undefined;
        return { configurable: true, enumerable: true, value: v, writable: true };
      }
    });
  }

  const nativeLocal = window.localStorage;
  const nativeSession = window.sessionStorage;
  Object.defineProperty(window, 'localStorage', { configurable: true, enumerable: true, value: wrap(nativeLocal) });
  Object.defineProperty(window, 'sessionStorage', { configurable: true, enumerable: true, value: wrap(nativeSession) });

  // Game does not use IndexedDB; prefix anyway so a future/open call cannot touch a live DB name.
  if (window.indexedDB) {
    const open = indexedDB.open.bind(indexedDB);
    const del = indexedDB.deleteDatabase.bind(indexedDB);
    indexedDB.open = function (name, version) { return open(PREFIX + String(name), version); };
    indexedDB.deleteDatabase = function (name) { return del(PREFIX + String(name)); };
  }
})();
