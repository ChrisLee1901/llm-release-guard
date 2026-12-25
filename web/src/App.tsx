import { lazy, Suspense, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Canary } from "./Canary";
import { Home } from "./Home";
import { stored, useI18n, type Key } from "./i18n";
import { Replay } from "./Replay";
import { Results } from "./Results";
import { ATTRIBUTION, REPO } from "./sources";
import { asset } from "./useJson";

const TryPage = lazy(() => import("./try/TryPage"));

function useHash() {
  return useSyncExternalStore(
    (changed) => {
      addEventListener("hashchange", changed);
      return () => removeEventListener("hashchange", changed);
    },
    () => location.hash,
  );
}

type Page = "home" | "replay" | "canary" | "results" | "try";
function route(hash: string): { page: Page; id?: string } {
  const [page, id] = hash.replace(/^#\/?/, "").split("/");
  if (page === "replay") return { page, id: id || undefined };
  return { page: TABS.find(([name]) => name === page)?.[0] ?? "home" };
}

const TABS: [Page, string, Key][] = [
  ["home", "#/", "nav.home"],
  ["replay", "#/replay", "nav.replay"],
  ["canary", "#/canary", "nav.canary"],
  ["results", "#/results", "nav.results"],
  ["try", "#/try", "nav.try"],
];

function ThemeButton() {
  const { t } = useI18n();
  const [theme, setTheme] = useState(
    () => stored.get("theme") ?? (window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light"),
  );
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      className="button"
      onClick={() => {
        document.documentElement.dataset.theme = next;
        stored.set("theme", next);
        setTheme(next);
      }}
    >
      {t(`toggle.${next}`)}
    </button>
  );
}

export function App() {
  const { t, lang, setLang } = useI18n();
  const { page, id } = route(useHash());
  const main = useRef<HTMLElement>(null);
  const last = useRef(page);

  useEffect(() => {
    document.title = `${t(`nav.${page}`)} · llm-release-guard`;
  }, [page, t]);

  useEffect(() => {
    if (last.current === page) return;
    last.current = page;
    scrollTo(0, 0);
    // the new H1 may only appear once its data or code has arrived
    const focus = () => {
      const h1 = main.current?.querySelector("h1");
      h1?.focus({ preventScroll: true });
      return Boolean(h1);
    };
    if (focus()) return;
    const observer = new MutationObserver(() => focus() && observer.disconnect());
    observer.observe(main.current!, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, [page]);

  return (
    <>
      <button type="button" className="button skip" onClick={() => main.current?.focus()}>
        {t("skip")}
      </button>
      <header>
        <a className="brand" href="#/">
          <img src={asset("favicon.svg")} alt="" width="24" height="24" />
          llm-release-guard
        </a>
        <nav aria-label={t("nav.label")} className="tabs">
          {TABS.map(([name, href, label]) => (
            <a key={name} href={href} aria-current={name === page ? "page" : undefined}>
              {t(label)}
            </a>
          ))}
        </nav>
        <div className="toggles">
          <button
            type="button"
            className="button"
            lang={lang === "vi" ? "en" : "vi"}
            aria-label={t("toggle.lang.label")}
            onClick={() => setLang(lang === "vi" ? "en" : "vi")}
          >
            {t("toggle.lang")}
          </button>
          <ThemeButton />
        </div>
      </header>
      <main ref={main} tabIndex={-1}>
        {page === "home" && <Home />}
        {page === "replay" && <Replay id={id} />}
        {page === "canary" && <Canary />}
        {page === "results" && <Results />}
        {page === "try" && (
          <Suspense fallback={null}>
            <TryPage />
          </Suspense>
        )}
      </main>
      <footer>
        <p>
          {t("footer.data")} <a href={ATTRIBUTION}>{t("footer.attribution")}</a>
        </p>
        <p>
          {t("footer.code")} <a href={REPO}>{t("footer.repo")}</a>. {t("footer.fonts")}{" "}
          <a href={asset("licences/archivo.txt")}>Archivo</a>, <a href={asset("licences/jetbrains-mono.txt")}>JetBrains Mono</a>{" "}
          (OFL). <a href="https://github.com/pyodide/pyodide">Pyodide</a> (MPL 2.0).
        </p>
      </footer>
    </>
  );
}
