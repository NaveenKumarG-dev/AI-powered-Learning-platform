"""Verify pyodide-worker.js network-lockdown bypass in a real Chromium Web Worker (offline mock, zero external traffic)."""
from playwright.sync_api import sync_playwright

JS_TEST = """async () => {
  return await new Promise((resolve) => {
    const code = `
      const blocked = () => { throw new Error('blocked'); };
      // Same pattern as frontend/public/pyodide-worker.js lines 20-38:
      self.fetch = blocked;
      self.XMLHttpRequest = function BlockedXHR() { throw new Error('blocked'); };
      if (typeof self.WebSocket !== 'undefined') {
        self.WebSocket = function BlockedWS() { throw new Error('blocked'); };
      }
      self.importScripts = blocked;

      // Test 1: direct call
      let directBlocked = false;
      try { self.fetch('http://127.0.0.1/'); } catch (e) { directBlocked = true; }

      // Test 2: delete shadowing own property to expose native WorkerGlobalScope.prototype.fetch!
      const proto = Object.getPrototypeOf(Object.getPrototypeOf(self));
      const hasProtoFetch = typeof proto?.fetch === 'function';
      delete self.fetch;
      const afterDeleteIsNative = self.fetch.toString().includes('[native code]');
      const afterDeleteNotBlocked = self.fetch !== blocked;

      self.postMessage({
        directBlocked,
        hasProtoFetch,
        afterDeleteIsNative,
        afterDeleteNotBlocked,
      });
    `;
    const blob = new Blob([code], { type: 'application/javascript' });
    const w = new Worker(URL.createObjectURL(blob));
    w.onmessage = (e) => { w.terminate(); resolve(e.data); };
    w.onerror = (e) => { w.terminate(); resolve({ err: e.message }); };
  });
}"""

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page()
    page.goto('about:blank')
    res = page.evaluate(JS_TEST)
    print('WORKER_LOCKDOWN_BYPASS_TEST:', res)
    b.close()
