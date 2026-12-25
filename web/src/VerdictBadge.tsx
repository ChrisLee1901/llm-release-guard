import type { ReactNode } from "react";
import { hasKey, useI18n } from "./i18n";

const SHAPES: Record<string, { shape: ReactNode; mark: string }> = {
  PROMOTE: { shape: <circle cx="12" cy="12" r="10" />, mark: "M7 12.5l3.4 3.4L17 9" },
  HOLD: { shape: <rect x="2.5" y="2.5" width="19" height="19" />, mark: "M7 12h10" },
  ROLLBACK: { shape: <path d="M8 2h8l6 6v8l-6 6H8l-6-6V8z" />, mark: "M17 12H7.5M11.5 7.5L7 12l4.5 4.5" },
  PAUSE: { shape: <path d="M12 1l11 11-11 11L1 12z" />, mark: "M9.5 8.5v7M14.5 8.5v7" },
};

/** Shape, word and (large size) one sentence. A decision we do not know never looks like PROMOTE. */
export function VerdictBadge({ decision, large = false }: { decision: string; large?: boolean }) {
  const { t } = useI18n();
  const known = Object.hasOwn(SHAPES, decision) ? decision : "HOLD";
  const { shape, mark } = SHAPES[known]!;
  const key = `verdict.${decision}`;
  const size = large ? 28 : 20;
  return (
    <span className={`verdict ${large ? "verdict-large" : ""}`} data-decision={known}>
      <span className="verdict-word">
        <svg viewBox="0 0 24 24" width={size} height={size} aria-hidden="true">
          <g className="verdict-shape">{shape}</g>
          <path className="verdict-mark" d={mark} />
        </svg>
        {decision}
      </span>
      {large && <span className="verdict-text">{t(hasKey(key) ? key : "verdict.unknown")}</span>}
    </span>
  );
}
