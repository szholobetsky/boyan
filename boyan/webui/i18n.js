// boyan UI — translations of the interface's own strings (the same languages as vyrii and the
// rest of the pantheon). Data is never translated: paths, names, terms. Each language is
// ui/lang/<code>.js filling I18N[code]; a missing key falls back to English, then to the key.
const I18N = {};
const LANGS = [['en', 'EN — English'], ['uk', 'UK — Українська'], ['de', 'DE — Deutsch'],
               ['fr', 'FR — Français'], ['es', 'ES — Español'], ['pt', 'PT — Português']];
let LANG = 'en';
try {
  const q = new URLSearchParams(location.search).get('lang');
  LANG = q || localStorage.getItem('boyan-lang') || 'en';
  if (q) localStorage.setItem('boyan-lang', q);
} catch (e) {}
if (!LANGS.some(([c]) => c === LANG)) LANG = 'en';

function t(key, vars) {
  let s = (I18N[LANG] && I18N[LANG][key]) ?? (I18N.en && I18N.en[key]) ?? key;
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] ?? m));
  return s;
}

function applyLang() {
  document.documentElement.lang = LANG;
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll('[data-i18n-html]').forEach(el => { el.innerHTML = t(el.dataset.i18nHtml); });
  document.querySelectorAll('[data-i18n-ph]').forEach(el => { el.placeholder = t(el.dataset.i18nPh); });
  document.querySelectorAll('[data-i18n-title]').forEach(el => { el.title = t(el.dataset.i18nTitle); });
}

const langHooks = [];
function setLang(code) {
  LANG = LANGS.some(([c]) => c === code) ? code : 'en';
  try { localStorage.setItem('boyan-lang', LANG); } catch (e) {}
  applyLang();
  langHooks.forEach(f => { try { f(); } catch (e) { console.error(e); } });
}
