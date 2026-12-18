import { LANGS, setSiteLang, siteLang } from "../lib/languages";
import Icon from "./Icon";

// Website language: 29 languages, including every South Indian language. The didis' own message language is set
// on each phone in the Simulator.
export default function LanguageMenu() {
  const cur = siteLang();
  return (
    <label className="notranslate relative inline-flex items-center gap-1.5 rounded-2xl bg-white px-2.5 py-1.5 shadow-sm ring-1 ring-pink-200 hover:ring-pink-400"
      title="भाषा बदलें · Change language" translate="no">
      <Icon name="globe" size={17} className="text-pink-600" />
      <span className="hidden text-left leading-tight md:block">
        <span className="block text-[10px] font-semibold text-mauve">भाषा · Language</span>
      </span>
      <select aria-label="Change language" value={cur} onChange={(e) => setSiteLang(e.target.value)}
        className="max-w-[9.5rem] cursor-pointer bg-transparent text-xs font-bold text-rose-ink outline-none">
        {LANGS.map((l) => (
          <option key={l.code} value={l.code}>{l.native} · {l.en}{l.code === "hi" ? " (मूल)" : ""}</option>
        ))}
      </select>
    </label>
  );
}
