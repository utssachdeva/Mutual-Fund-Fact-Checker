import { FormEvent, useEffect, useId, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  CalendarCheck,
  Coins,
  ExternalLink,
  FileDown,
  Gauge,
  Info,
  Lock,
  LockKeyhole,
  LogOut,
  Percent,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sprout,
  Target,
} from "lucide-react";
import {
  AskResponse,
  MetaResponse,
  RefreshResponse,
  askFact,
  fetchMeta,
  triggerDataRefresh,
} from "./api";
import { AnswerPanel, resolvePanelState } from "./components/AnswerPanel";
import { RisingLine } from "./components/RisingLine";
import { scanPii } from "./lib/pii";
import {
  DEFAULT_EXAMPLE_CARDS,
  FACT_CHIPS,
  SCHEME_DISPLAY,
  composeQuery,
  formatDisplayDate,
} from "./lib/schemes";

const FACT_ICONS: Record<string, typeof Percent> = {
  expense: Percent,
  exit: LogOut,
  sip: Coins,
  lockin: Lock,
  risk: Gauge,
  bench: Target,
  statements: FileDown,
};

const ICON = { size: 16, strokeWidth: 1.75 } as const;

export default function App() {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const answerRef = useRef<HTMLDivElement>(null);

  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState<AskResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [piiBlocked, setPiiBlocked] = useState(false);
  const [lastAsked, setLastAsked] = useState("");

  const [refreshing, setRefreshing] = useState(false);
  const [refreshResult, setRefreshResult] = useState<RefreshResponse | null>(
    null
  );
  const [selectedFacts, setSelectedFacts] = useState<string[]>([]);
  const [selectedSchemeId, setSelectedSchemeId] = useState<string | null>(null);

  useEffect(() => {
    fetchMeta()
      .then(setMeta)
      .catch(() => {
        /* keep UI usable with defaults */
      });
  }, []);

  function scrollToAnswer() {
    requestAnimationFrame(() => {
      answerRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  async function submitQuery(q: string) {
    const trimmed = q.trim();
    if (!trimmed) return;

    const pii = scanPii(trimmed);
    if (pii.blocked) {
      setPiiBlocked(true);
      setResponse(null);
      setError(null);
      setLastAsked(trimmed);
      setLoading(false);
      scrollToAnswer();
      return;
    }

    setPiiBlocked(false);
    setLoading(true);
    setError(null);
    setLastAsked(trimmed);
    scrollToAnswer();
    try {
      const data = await askFact(trimmed);
      setResponse(data);
    } catch (err) {
      setResponse(null);
      setError(
        err instanceof Error
          ? err.message
          : "Could not reach the FundFacts API."
      );
    } finally {
      setLoading(false);
      scrollToAnswer();
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void submitQuery(query);
  }

  function handleAsk(q: string) {
    setQuery(q);
    void submitQuery(q);
  }

  function syncQueryFromPills(facts: string[], schemeId: string | null) {
    const next = composeQuery(facts, schemeId);
    if (next) {
      setQuery(next);
      setPiiBlocked(false);
    } else if (facts.length === 0) {
      setQuery("");
    }
    inputRef.current?.focus();
  }

  function toggleFact(factId: string) {
    const next = selectedFacts.includes(factId)
      ? selectedFacts.filter((id) => id !== factId)
      : [...selectedFacts, factId];
    setSelectedFacts(next);
    syncQueryFromPills(next, selectedSchemeId);
  }

  function selectScheme(schemeId: string) {
    const next = selectedSchemeId === schemeId ? null : schemeId;
    setSelectedSchemeId(next);
    syncQueryFromPills(selectedFacts, next);
  }

  async function handleRefresh() {
    setRefreshing(true);
    try {
      const res = await triggerDataRefresh();
      setRefreshResult(res);
      if (res.last_updated && meta) {
        setMeta({ ...meta, last_updated: res.last_updated });
      }
    } catch (err) {
      setRefreshResult({
        ok: false,
        mode: "error",
        message:
          err instanceof Error ? err.message : "Failed to trigger refresh.",
      });
    } finally {
      setRefreshing(false);
    }
  }

  const maxChars = meta?.max_query_chars ?? 500;
  const lastUpdated = meta?.last_updated;
  const exampleCards = buildExampleCards(meta?.example_questions);
  const panelState = resolvePanelState(response, {
    loading,
    error,
    piiBlocked,
  });

  const schemeById = new Map(
    (meta?.schemes ?? []).map((s) => [s.scheme_id, s])
  );

  return (
    <div className="ff-page">
      <div className="ff-disclaimer-bar" role="region" aria-label="Disclaimer">
        <Info size={16} strokeWidth={1.75} aria-hidden="true" />
        <span className="ff-disclaimer-strong">
          {meta?.disclaimer ?? "Facts-only. No investment advice."}
        </span>
        <span className="ff-disclaimer-sub">
          Answers come only from official and provided scheme sources.
        </span>
      </div>

      <div className="ff-shell">
        <header className="ff-header">
          <div className="ff-brand-row">
            <div className="ff-brand-mark" aria-hidden="true">
              <ShieldCheck size={22} strokeWidth={1.75} />
            </div>
            <div className="ff-brand-text">
              <h1 className="ff-brand">FundFacts</h1>
              <span className="ff-tagline">
                HDFC Mutual Fund · 5 Direct Growth schemes
              </span>
            </div>
          </div>
          <div className="ff-header-actions">
            <span className="ff-updated-chip">
              <CalendarCheck size={14} strokeWidth={1.75} aria-hidden="true" />
              Data updated {formatDisplayDate(lastUpdated)}
              <span className="ff-updated-note">· refreshes daily 10:30 IST</span>
            </span>
            <button
              type="button"
              className="ff-btn-ghost"
              onClick={handleRefresh}
              disabled={refreshing}
              aria-label="Refresh data"
            >
              <RefreshCw
                size={14}
                strokeWidth={1.75}
                className={refreshing ? "ff-spin" : undefined}
                aria-hidden="true"
              />
              Refresh
            </button>
          </div>
        </header>

        {refreshResult && (
          <div
            className={`ff-status-banner ${
              refreshResult.ok ? "ff-status-ok" : "ff-status-caution"
            }`}
            role="status"
          >
            <span>{refreshResult.message}</span>
            {refreshResult.actions_url && (
              <a
                href={refreshResult.actions_url}
                target="_blank"
                rel="noopener noreferrer"
              >
                View workflow run
                <ExternalLink size={12} strokeWidth={1.75} aria-hidden="true" />
              </a>
            )}
          </div>
        )}

        <section className="ff-hero">
          <div className="ff-hero-copy">
            <h2 className="ff-display">Clear facts. Confident decisions.</h2>
            <p className="ff-hero-sub">
              Hi, I&apos;m FundFacts. Ask about expense ratios, exit loads, SIP
              minimums, riskometer levels, benchmarks or statements, and get a
              short answer with its official source every time.
            </p>
            <div className="ff-trust-row">
              <span className="ff-trust-chip">
                <BadgeCheck {...ICON} aria-hidden="true" />
                Every answer cited
              </span>
              <span className="ff-trust-chip">
                <CalendarCheck {...ICON} aria-hidden="true" />
                Refreshed daily
              </span>
              <span className="ff-trust-chip">
                <LockKeyhole {...ICON} aria-hidden="true" />
                No personal data stored
              </span>
            </div>
          </div>
          <RisingLine />
        </section>

        <section className="ff-ask-card" aria-labelledby={inputId}>
          <label id={inputId} htmlFor="ff-query" className="ff-ask-label">
            Ask a scheme fact
          </label>
          <form className="ff-ask-form" onSubmit={handleSubmit}>
            <input
              ref={inputRef}
              id="ff-query"
              type="text"
              className="ff-input"
              value={query}
              maxLength={maxChars}
              onChange={(e) => {
                setQuery(e.target.value);
                if (piiBlocked) setPiiBlocked(false);
              }}
              placeholder="e.g. What is the exit load for HDFC Mid Cap Fund?"
              autoComplete="off"
            />
            <button
              type="submit"
              className="ff-btn-primary"
              disabled={loading || !query.trim()}
            >
              Get the fact
              <ArrowRight size={18} strokeWidth={1.75} aria-hidden="true" />
            </button>
          </form>
          <p className="ff-privacy-hint">
            <ShieldAlert size={14} strokeWidth={1.75} aria-hidden="true" />
            Please don&apos;t enter PAN, Aadhaar, account numbers, OTPs, email or
            phone. I never need them.
          </p>

          <div className="ff-pill-rows">
            <div className="ff-pill-row">
              <span className="ff-pill-row-label">Fact type</span>
              <div
                className="ff-fact-chips"
                role="group"
                aria-label="Fact types (multi-select)"
              >
                {FACT_CHIPS.map((chip) => {
                  const Icon = FACT_ICONS[chip.id] ?? Percent;
                  const selected = selectedFacts.includes(chip.id);
                  return (
                    <button
                      key={chip.id}
                      type="button"
                      className={`ff-fact-chip${selected ? " is-selected" : ""}`}
                      aria-pressed={selected}
                      onClick={() => toggleFact(chip.id)}
                    >
                      <Icon {...ICON} aria-hidden="true" />
                      {chip.label}
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="ff-pill-row">
              <span className="ff-pill-row-label">Fund</span>
              <div
                className="ff-fact-chips"
                role="group"
                aria-label="Fund name"
              >
                {SCHEME_DISPLAY.map((scheme) => {
                  const selected = selectedSchemeId === scheme.scheme_id;
                  return (
                    <button
                      key={scheme.scheme_id}
                      type="button"
                      className={`ff-fact-chip ff-fund-chip${selected ? " is-selected" : ""}`}
                      aria-pressed={selected}
                      onClick={() => selectScheme(scheme.scheme_id)}
                    >
                      {scheme.pillLabel}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </section>

        <div className="ff-answer-wrap" ref={answerRef}>
          <h3 className="ff-section-title">Your answer</h3>
          {panelState === "empty" ? (
            <section className="ff-answer ff-answer-empty" aria-live="polite">
              <div className="ff-empty-inner">
                <Sprout
                  size={28}
                  strokeWidth={1.75}
                  className="ff-empty-sprout"
                  aria-hidden="true"
                />
                <p className="ff-empty-copy">
                  Every good decision starts with the right facts. Pick an
                  example or ask your own question.
                </p>
              </div>
            </section>
          ) : (
            <AnswerPanel
              state={panelState}
              response={response}
              query={lastAsked}
              error={error}
              onRetry={() => void submitQuery(query || lastAsked)}
              onAsk={handleAsk}
            />
          )}
        </div>

        <section className="ff-examples" aria-label="Example questions">
          <h3 className="ff-section-title">Try one of these</h3>
          <div className="ff-example-grid">
            {exampleCards.map((card) => {
              const Icon = FACT_ICONS[card.factId] ?? Percent;
              return (
                <button
                  key={card.question}
                  type="button"
                  className="ff-example-card"
                  onClick={() => handleAsk(card.question)}
                  disabled={loading}
                >
                  <span className="ff-example-top">
                    <Icon size={18} strokeWidth={1.75} aria-hidden="true" />
                    <span className="ff-example-tag">{card.tag}</span>
                    <ArrowUpRight
                      size={16}
                      strokeWidth={1.75}
                      className="ff-example-arrow"
                      aria-hidden="true"
                    />
                  </span>
                  <span className="ff-example-q">{card.question}</span>
                </button>
              );
            })}
          </div>
        </section>

        <section className="ff-schemes" aria-label="Schemes covered">
          <h3 className="ff-section-title">Schemes covered</h3>
          <div className="ff-scheme-grid">
            {SCHEME_DISPLAY.map((scheme) => {
              const live = schemeById.get(scheme.scheme_id);
              const href = live?.source_url || scheme.source_url;
              return (
                <article key={scheme.scheme_id} className="ff-scheme-card">
                  <span className="ff-scheme-cat">{scheme.category}</span>
                  <h4 className="ff-scheme-name">{scheme.shortName}</h4>
                  <span className="ff-risk-pill">
                    <Gauge size={12} strokeWidth={1.75} aria-hidden="true" />
                    Riskometer: {scheme.riskLabel}
                  </span>
                  <a
                    className="ff-scheme-link"
                    href={href}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    View source
                    <ExternalLink
                      size={12}
                      strokeWidth={1.75}
                      aria-hidden="true"
                    />
                  </a>
                </article>
              );
            })}
          </div>
        </section>

        <footer className="ff-footer">
          <p className="ff-footer-disclaimer">
            <Info size={14} strokeWidth={1.75} aria-hidden="true" />
            Facts-only. No investment advice.
          </p>
          <p className="ff-footer-sources">
            Sources: HDFC Mutual Fund, AMFI, SEBI, and the provided Groww scheme
            pages.
          </p>
          <p className="ff-footer-privacy">
            <LockKeyhole size={14} strokeWidth={1.75} aria-hidden="true" />
            Personal data (PAN, Aadhaar, phone, email) is never stored.
          </p>
          <p className="ff-footer-note">
            Educational project. Not affiliated with HDFC AMC, Groww, AMFI or
            SEBI.
          </p>
        </footer>
      </div>
    </div>
  );
}

function buildExampleCards(fromMeta?: string[]) {
  if (!fromMeta?.length) return DEFAULT_EXAMPLE_CARDS;
  return fromMeta.slice(0, 3).map((question, i) => {
    const fallback = DEFAULT_EXAMPLE_CARDS[i] ?? DEFAULT_EXAMPLE_CARDS[0];
    return {
      ...fallback,
      question,
    };
  });
}
