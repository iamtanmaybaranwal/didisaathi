// Languages for the website (translated in the browser by Google's website translator) and for the didis'
// messages (translated by the server). Same list on both sides; codes are Google Translate codes.
export const LANGS: { code: string; en: string; native: string }[] = [
  { code: "hi", en: "Hindi", native: "हिन्दी" },
  { code: "en", en: "English", native: "English" },
  { code: "kn", en: "Kannada", native: "ಕನ್ನಡ" },
  { code: "ta", en: "Tamil", native: "தமிழ்" },
  { code: "te", en: "Telugu", native: "తెలుగు" },
  { code: "ml", en: "Malayalam", native: "മലയാളം" },
  { code: "tcy", en: "Tulu", native: "ತುಳು" },
  { code: "mr", en: "Marathi", native: "मराठी" },
  { code: "gu", en: "Gujarati", native: "ગુજરાતી" },
  { code: "bn", en: "Bengali", native: "বাংলা" },
  { code: "pa", en: "Punjabi", native: "ਪੰਜਾਬੀ" },
  { code: "or", en: "Odia", native: "ଓଡ଼ିଆ" },
  { code: "as", en: "Assamese", native: "অসমীয়া" },
  { code: "ur", en: "Urdu", native: "اردو" },
  { code: "gom", en: "Konkani", native: "कोंकणी" },
  { code: "mai", en: "Maithili", native: "मैथिली" },
  { code: "bho", en: "Bhojpuri", native: "भोजपुरी" },
  { code: "awa", en: "Awadhi", native: "अवधी" },
  { code: "hne", en: "Chhattisgarhi", native: "छत्तीसगढ़ी" },
  { code: "mwr", en: "Marwari", native: "मारवाड़ी" },
  { code: "sa", en: "Sanskrit", native: "संस्कृतम्" },
  { code: "ne", en: "Nepali", native: "नेपाली" },
  { code: "sd", en: "Sindhi", native: "سنڌي" },
  { code: "ks", en: "Kashmiri", native: "کٲشُر" },
  { code: "doi", en: "Dogri", native: "डोगरी" },
  { code: "mni-Mtei", en: "Manipuri", native: "ꯃꯤꯇꯩꯂꯣꯟ" },
  { code: "sat", en: "Santali", native: "ᱥᱟᱱᱛᱟᱲᱤ" },
  { code: "lus", en: "Mizo", native: "Mizo ṭawng" },
  { code: "brx", en: "Bodo", native: "बड़ो" },
];

export const langLabel = (code?: string | null) => {
  const l = LANGS.find((x) => x.code === (code || "hi"));
  return l ? `${l.native} · ${l.en}` : code || "हिन्दी";
};

// BCP-47 tag for the browser's speech voices
export const speechTag = (code?: string | null) => {
  const c = (code || "hi").split("-")[0];
  if (c === "or") return "or-IN";
  return `${c}-IN`;
};

// ---- website language (Google website translator) ----
const COOKIE = "googtrans";

export function siteLang(): string {
  const m = document.cookie.match(/(?:^|;\s*)googtrans=\/[^/]*\/([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "hi";
}

export function setSiteLang(code: string) {
  const host = window.location.hostname;
  const expire = "expires=Thu, 01 Jan 1970 00:00:00 GMT";
  // clear every copy first (the translator also writes one on the parent domain)
  for (const d of ["", `domain=${host};`, `domain=.${host};`]) document.cookie = `${COOKIE}=; ${d} path=/; ${expire}`;
  if (code && code !== "hi") {
    document.cookie = `${COOKIE}=/auto/${code}; path=/`;
    document.cookie = `${COOKIE}=/auto/${code}; domain=${host}; path=/`;
  }
  try { localStorage.setItem("site_lang", code); } catch { /* private mode */ }
  window.location.reload();
}

let loaded = false;

// Load the translator only when a language other than Hindi is chosen.
export function startSiteTranslator() {
  if (loaded || siteLang() === "hi") return;
  loaded = true;
  // React and the translator both change the page; make DOM removals tolerant so the app never crashes.
  const rc = Node.prototype.removeChild;
  Node.prototype.removeChild = function <T extends Node>(this: Node, child: T): T {
    if (child.parentNode !== this) return child;
    return rc.call(this, child) as T;
  };
  const ib = Node.prototype.insertBefore;
  Node.prototype.insertBefore = function <T extends Node>(this: Node, node: T, ref: Node | null): T {
    if (ref && ref.parentNode !== this) return ib.call(this, node, null) as T;
    return ib.call(this, node, ref) as T;
  };
  const host = document.createElement("div");
  host.id = "google_translate_element";
  host.style.display = "none";
  document.body.appendChild(host);
  (window as any).googleTranslateElementInit = () => {
    const g = (window as any).google;
    if (g?.translate?.TranslateElement) {
      new g.translate.TranslateElement({ pageLanguage: "auto", autoDisplay: false }, "google_translate_element");
    }
  };
  const s = document.createElement("script");
  s.src = "https://translate.google.com/translate_a/element.js?cb=googleTranslateElementInit";
  s.async = true;
  document.body.appendChild(s);
}
