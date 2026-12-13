import type { ReactNode } from "react";
import {
  BadgeCheck,
  CalendarCheck,
  CloudOff,
  Compass,
  ExternalLink,
  FileDown,
  GraduationCap,
  Info,
  LockKeyhole,
  SearchX,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import type { AskResponse } from "../api";
import { maskPiiForDisplay } from "../lib/pii";
import {
  SCHEME_DISPLAY,
  citationDomain,
  citationTitle,
} from "../lib/schemes";

export type PanelState =
  | "empty"
  | "loading"
  | "error"
  | "fact"
  | "process"
  | "performance_redirect"
  | "refusal"
  | "out_of_scope"
  | "pii_blocked"
  | "cannot_verify";

const ICON = { size: 18, strokeWidth: 1.75 } as const;

function stripTrailingFooter(text: string): string {
  return text
    .replace(/\s*Last updated from sources:\s*\S+.*$/is, "")
    .replace(/\s*Facts-only\.\s*No investment advice\.\s*$/i, "")
    .trim();
}

/** Bold key numbers / percentages for fact answers without inventing values. */
function emphasizeNumbers(text: string): ReactNode {
  const parts = text.split(/(\d[\d,]*(?:\.\d+)?%?|₹[\d,]+(?:\.\d+)?|\[[^\]]+\])/g);
  return parts.map((part, i) => {
    if (/^(\d[\d,]*(?:\.\d+)?%?|₹[\d,]+(?:\.\d+)?|\[[^\]]+\])$/.test(part)) {
      return (
        <strong key={i} className="ff-num">
          {part}
        </strong>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

export function resolvePanelState(
  response: AskResponse | null,
  opts: { loading: boolean; error: string | null; piiBlocked: boolean }
): PanelState {
  if (opts.piiBlocked) return "pii_blocked";
  if (opts.loading) return "loading";
  if (opts.error) return "error";
  if (!response) return "empty";

  const text = (response.text || "").toLowerCase();
  if (response.visual_kind === "answer") {
    if (/how (do|can|to)|download|statement|capital gains/.test(text)) {
      return "process";
    }
    return "fact";
  }
  if (response.visual_kind === "factsheet_redirect") return "performance_redirect";
  if (response.visual_kind === "insufficient") return "cannot_verify";

  if (
    text.includes("personal or account") ||
    text.includes("pan, aadhaar") ||
    text.includes("personal details")
  ) {
    return "pii_blocked";
  }
  if (
    text.includes("outside the facts") ||
    text.includes("five allowlisted") ||
    text.includes("only answer objective") ||
    text.includes("only cover") ||
    text.includes("currently cover only five")
  ) {
    return "out_of_scope";
  }
  if (
    text.includes("verified source for that") ||
    text.includes("couldn't find a verified") ||
    text.includes("couldn’t find a verified") ||
    text.includes("enough verified context")
  ) {
    return "cannot_verify";
  }
  return "refusal";
}

interface AnswerPanelProps {
  state: PanelState;
  response: AskResponse | null;
  query: string;
  error: string | null;
  onRetry: () => void;
  onAsk: (q: string) => void;
}

export function AnswerPanel({
  state,
  response,
  query,
  error,
  onRetry,
  onAsk,
}: AnswerPanelProps) {
  if (state === "empty") {
    return null;
  }

  if (state === "loading") {
    return (
      <section
        className="ff-answer ff-answer-loading"
        aria-live="polite"
        aria-busy="true"
      >
        <header className="ff-answer-head ff-answer-head-surface">
          <ShieldCheck {...ICON} className="ff-pulse" aria-hidden="true" />
          <h2 className="ff-answer-title">Checking official sources…</h2>
        </header>
        <div className="ff-skel">
          <div className="ff-skel-line ff-skel-wide" />
          <div className="ff-skel-line" />
          <div className="ff-skel-line ff-skel-short" />
          <div className="ff-skel-pills">
            <div className="ff-skel-pill" />
            <div className="ff-skel-pill" />
          </div>
        </div>
      </section>
    );
  }

  if (state === "error") {
    return (
      <section className="ff-answer ff-answer-error" role="alert" aria-live="polite">
        <header className="ff-answer-head ff-answer-head-surface">
          <CloudOff {...ICON} aria-hidden="true" />
          <h2 className="ff-answer-title">Something went wrong</h2>
        </header>
        <p className="ff-answer-body">
          {error || "Please try again in a moment."}
        </p>
        <footer className="ff-answer-foot">
          <button type="button" className="ff-btn-primary" onClick={onRetry}>
            Retry
          </button>
        </footer>
      </section>
    );
  }

  if (state === "pii_blocked") {
    return (
      <section className="ff-answer ff-answer-pii" aria-live="polite">
        <header className="ff-answer-head ff-answer-head-surface">
          <ShieldAlert {...ICON} className="ff-icon-caution" aria-hidden="true" />
          <h2 className="ff-answer-title">Let&apos;s keep that private</h2>
        </header>
        {query && (
          <p className="ff-pii-echo">{maskPiiForDisplay(query)}</p>
        )}
        <div className="ff-caution-box">
          It looks like your question includes personal details (like a PAN or
          phone number). Please remove them; I don&apos;t need them to answer.
        </div>
        <footer className="ff-answer-foot ff-answer-foot-muted">
          <LockKeyhole size={14} strokeWidth={1.75} aria-hidden="true" />
          <span>Checked on your device first. Nothing was sent or saved.</span>
        </footer>
      </section>
    );
  }

  const body = stripTrailingFooter(response?.text || "");
  const url = response?.citation_url || null;
  const updated = response?.last_updated || null;

  if (state === "fact" || state === "process") {
    return (
      <section className="ff-answer ff-answer-fact ff-answer-enter" aria-live="polite">
        <header className="ff-answer-head ff-answer-head-primary">
          {state === "process" ? (
            <FileDown {...ICON} aria-hidden="true" />
          ) : (
            <BadgeCheck {...ICON} aria-hidden="true" />
          )}
          <h2 className="ff-answer-title">
            {state === "process" ? "How to" : "Verified fact"}
          </h2>
          <span className="ff-tag">HDFC Direct Growth</span>
        </header>
        {query && <p className="ff-answer-q">{query}</p>}
        <p className="ff-answer-body ff-answer-body-l">{emphasizeNumbers(body)}</p>
        <AnswerFooter url={url} updated={updated} />
      </section>
    );
  }

  if (state === "performance_redirect") {
    return (
      <section
        className="ff-answer ff-answer-perf ff-answer-enter"
        aria-live="polite"
      >
        <header className="ff-answer-head ff-answer-head-sunrise">
          <TrendingUp {...ICON} aria-hidden="true" />
          <h2 className="ff-answer-title">Performance lives in the factsheet</h2>
        </header>
        <p className="ff-answer-body">
          {body ||
            "I don't share return figures or comparisons. The official factsheet has the latest performance data."}
        </p>
        <AnswerFooter
          url={url}
          updated={updated}
          linkLabel={url ? `${citationTitle(url)}` : undefined}
          emphasizeLink
        />
      </section>
    );
  }

  if (state === "refusal") {
    return (
      <section
        className="ff-answer ff-answer-refusal ff-answer-enter"
        aria-live="polite"
      >
        <header className="ff-answer-head ff-answer-head-calm">
          <Compass {...ICON} aria-hidden="true" />
          <h2 className="ff-answer-title">I can only share facts</h2>
        </header>
        {query && <p className="ff-answer-q">{query}</p>}
        <p className="ff-answer-body">
          {body ||
            "I can only share facts about these schemes, not advice or comparisons."}
        </p>
        <div className="ff-suggest">
          <span className="ff-suggest-label">You could ask:</span>
          <button
            type="button"
            className="ff-suggest-chip"
            onClick={() =>
              onAsk(
                "What is the riskometer level of HDFC Mid Cap Fund – Direct Growth?"
              )
            }
          >
            Riskometer of HDFC Mid Cap?
          </button>
          <button
            type="button"
            className="ff-suggest-chip"
            onClick={() =>
              onAsk("What is the exit load for HDFC Mid Cap Fund – Direct Growth?")
            }
          >
            Its exit load?
          </button>
        </div>
        {url && (
          <footer className="ff-answer-foot">
            <a
              className="ff-edu-link"
              href={url}
              target="_blank"
              rel="noopener noreferrer"
            >
              <GraduationCap size={16} strokeWidth={1.75} aria-hidden="true" />
              Learn how to evaluate funds · {citationDomain(url)}
            </a>
          </footer>
        )}
      </section>
    );
  }

  if (state === "out_of_scope") {
    return (
      <section
        className="ff-answer ff-answer-scope ff-answer-enter"
        aria-live="polite"
      >
        <header className="ff-answer-head ff-answer-head-calm">
          <Info {...ICON} aria-hidden="true" />
          <h2 className="ff-answer-title">Not covered yet</h2>
        </header>
        <p className="ff-answer-body">
          {body ||
            "I currently cover only five HDFC Direct Growth schemes. Try asking about one of these."}
        </p>
        <div className="ff-scheme-chips">
          {SCHEME_DISPLAY.map((s) => (
            <button
              key={s.scheme_id}
              type="button"
              className="ff-scheme-chip"
              onClick={() => onAsk(s.askHint)}
            >
              {s.shortName.replace("HDFC ", "")}
            </button>
          ))}
        </div>
      </section>
    );
  }

  // cannot_verify
  return (
    <section
      className="ff-answer ff-answer-verify ff-answer-enter"
      aria-live="polite"
    >
      <header className="ff-answer-head ff-answer-head-surface">
        <SearchX {...ICON} aria-hidden="true" />
        <h2 className="ff-answer-title">Couldn&apos;t verify that</h2>
      </header>
      <p className="ff-answer-body">
        {body ||
          "I couldn't find a verified answer in my sources. The scheme page below is the best place to check."}
      </p>
      <AnswerFooter url={url} updated={updated} outlineLink />
    </section>
  );
}

function AnswerFooter({
  url,
  updated,
  linkLabel,
  emphasizeLink,
  outlineLink,
}: {
  url: string | null;
  updated: string | null;
  linkLabel?: string;
  emphasizeLink?: boolean;
  outlineLink?: boolean;
}) {
  return (
    <footer className="ff-answer-foot">
      {url && (
        <a
          className={
            outlineLink
              ? "ff-source-chip ff-source-chip-outline"
              : emphasizeLink
                ? "ff-source-chip ff-source-chip-strong"
                : "ff-source-chip"
          }
          href={url}
          target="_blank"
          rel="noopener noreferrer"
        >
          <ExternalLink size={14} strokeWidth={1.75} aria-hidden="true" />
          <span className="ff-source-chip-text">
            {linkLabel || citationTitle(url)}
            <span className="ff-source-domain">{citationDomain(url)}</span>
          </span>
        </a>
      )}
      {updated && (
        <span className="ff-updated">
          <CalendarCheck size={14} strokeWidth={1.75} aria-hidden="true" />
          Last updated from sources: {updated}
        </span>
      )}
    </footer>
  );
}
