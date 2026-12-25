import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import en from "./en.json";
import vi from "./vi.json";

export type Lang = "vi" | "en";
export type Key = keyof typeof vi;
const TEXT: Record<Lang, Record<Key, string>> = { vi, en };
const LOCALE = { vi: "vi-VN", en: "en-US" };

export const hasKey = (key: string): key is Key => Object.hasOwn(vi, key);

export function translate(lang: Lang, key: Key, vars: Record<string, string | number> = {}) {
  return TEXT[lang][key].replace(/\{(\w+)\}/g, (all, name: string) => String(vars[name] ?? all));
}

/** 0-1 scale with three decimals like `lrg gate`; the minus is U+2212. */
export function formatNumber(lang: Lang, value: number, { digits = 3, sign = false } = {}) {
  return new Intl.NumberFormat(LOCALE[lang], {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    signDisplay: sign ? "exceptZero" : "negative",
  })
    .format(value)
    .replace("-", "−");
}

function make(lang: Lang) {
  return {
    lang,
    t: (key: Key, vars?: Record<string, string | number>) => translate(lang, key, vars),
    num: (value: number, digits?: number) => formatNumber(lang, value, { digits }),
    signed: (value: number) => formatNumber(lang, value, { sign: true }),
    int: (value: number) => new Intl.NumberFormat(LOCALE[lang]).format(value),
    percent: (value: number) => new Intl.NumberFormat(LOCALE[lang], { style: "percent" }).format(value),
  };
}

type I18n = ReturnType<typeof make> & { setLang: (lang: Lang) => void };
const Context = createContext<I18n>({ ...make("vi"), setLang: () => {} });
export const useI18n = () => useContext(Context);

/** localStorage can be blocked; a preference is not worth a crash. */
export const stored = {
  get(key: string) {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  },
  set(key: string, value: string) {
    try {
      localStorage.setItem(key, value);
    } catch {
      // keep the choice for this visit only
    }
  },
};

function firstLang(): Lang {
  const saved = stored.get("lang");
  if (saved === "vi" || saved === "en") return saved;
  return navigator.language.toLowerCase().startsWith("vi") ? "vi" : "en";
}

export function I18nProvider({ children, initial }: { children: ReactNode; initial?: Lang }) {
  const [lang, setLang] = useState<Lang>(() => initial ?? firstLang());
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const value = useMemo(
    () => ({
      ...make(lang),
      setLang: (next: Lang) => {
        stored.set("lang", next);
        setLang(next);
      },
    }),
    [lang],
  );
  return <Context value={value}>{children}</Context>;
}
