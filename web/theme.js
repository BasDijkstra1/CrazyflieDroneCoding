// Licht of donker thema. Wordt vóór de pagina geladen, zodat er niets flitst.
(function () {
  const KEY = 'cf-theme';
  let theme = 'dark';
  try { theme = localStorage.getItem(KEY) || 'dark'; } catch (e) { /* opslag niet beschikbaar */ }
  if (theme !== 'light') theme = 'dark';
  const cache = {};
  document.documentElement.dataset.theme = theme;
  window.CFTheme = {
    get: () => theme,
    // Kleur uit de CSS-variabelen, voor canvas en 3D
    color(name) {
      if (!cache[name]) cache[name] = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      return cache[name];
    },
    set(t) {
      theme = t === 'light' ? 'light' : 'dark';
      try { localStorage.setItem(KEY, theme); } catch (e) { /* ok */ }
      document.documentElement.dataset.theme = theme;
      for (const k of Object.keys(cache)) delete cache[k];
      window.dispatchEvent(new CustomEvent('themechange', { detail: theme }));
    },
    toggle() { this.set(theme === 'light' ? 'dark' : 'light'); },
  };
})();
