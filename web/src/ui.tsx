import type { ReactNode } from "react";
import { useI18n } from "./i18n";
import type { Load } from "./useJson";

/** Terminal escapes and bidirectional overrides, as in lrg.core.report: they could make output read differently. */
const CONTROL = /[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/g;
export const printable = (text: string) => text.replace(CONTROL, "\ufffd");

export function ErrorBox({ children, retry }: { children: ReactNode; retry?: () => void }) {
  const { t } = useI18n();
  return (
    <div className="error" role="alert">
      <div>
        <strong>{t("error.prefix")}</strong> {children}
      </div>
      {retry && (
        <button type="button" className="button" onClick={retry}>
          {t("retry")}
        </button>
      )}
    </div>
  );
}

export function Loaded<T>({ load, children }: { load: Load<T>; children: (data: T) => ReactNode }) {
  const { t } = useI18n();
  if (load.failed) return <ErrorBox retry={load.retry}>{t("error.data")}</ErrorBox>;
  if (!load.data) return <p aria-live="polite">{t("loading")}</p>;
  return children(load.data);
}

/** JSON with ", " and ": " like json.dumps. Newlines inside strings are escaped, so only layout is removed. */
const oneLine = (value: unknown) =>
  (JSON.stringify(value, null, 1) ?? "").replace(/,\n */g, ", ").replace(/\n */g, "");

/** Untrusted text: a text node in a <pre>, never markup. Objects go on one line, like the model outputs beside them. */
export function Output({ label, value, lang }: { label: string; value: unknown; lang?: string }) {
  const { t } = useI18n();
  const text = typeof value === "string" ? value : oneLine(value);
  return (
    <div className="output">
      <span className="small quiet">{label}</span>
      <pre tabIndex={0} role="group" aria-label={label}>
        {text ? <span lang={lang}>{printable(text)}</span> : t("failures.empty")}
      </pre>
    </div>
  );
}
