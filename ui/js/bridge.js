/* Folder Locker bridge client. */
(function () {
  const listeners = new Map();

  function ensureBridge() {
    if (window.pywebview && window.pywebview.api) return window.pywebview.api;
    throw new Error("Python bridge is not ready.");
  }

  window.FL = {
    async call(name, ...args) {
      const api = ensureBridge();
      const method = api[name];
      if (typeof method !== "function") throw new Error(`Unknown bridge method: ${name}`);
      const response = await method(...args);
      if (response && response.ok === false) {
        const error = new Error(response.error && response.error.message ? response.error.message : "Operation failed.");
        error.code = response.error && response.error.code ? response.error.code : "INTERNAL_ERROR";
        throw error;
      }
      return response && Object.prototype.hasOwnProperty.call(response, "data") ? response.data : response;
    },
    on(name, handler) {
      if (!listeners.has(name)) listeners.set(name, new Set());
      listeners.get(name).add(handler);
      return () => listeners.get(name) && listeners.get(name).delete(handler);
    },
    emit(name, payload) {
      const handlers = listeners.get(name);
      if (!handlers) return;
      handlers.forEach((handler) => {
        try { handler(payload || {}); } catch (error) { console.error(error); }
      });
    },
  };

  window.addEventListener("pywebviewready", () => {
    window.dispatchEvent(new CustomEvent("fl:bridge-ready"));
  });
})();
