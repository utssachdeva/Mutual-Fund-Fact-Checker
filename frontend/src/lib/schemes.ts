/** Static scheme display metadata for the Scheme strip (risk labels stay placeholders until sourced). */

export interface SchemeDisplay {
  scheme_id: string;
  shortName: string;
  /** Full scheme name for composed questions */
  fullName: string;
  pillLabel: string;
  category: string;
  riskLabel: string;
  /** Prefill when chip clicked from out-of-scope panel */
  askHint: string;
  /** Provided corpus URL (brief material); prefer live meta URL when available */
  source_url: string;
}

export const SCHEME_DISPLAY: SchemeDisplay[] = [
  {
    scheme_id: "hdfc-large-cap-fund-direct-growth",
    shortName: "HDFC Large Cap",
    fullName: "HDFC Large Cap Fund – Direct Growth",
    pillLabel: "Large Cap",
    category: "Equity · Large Cap",
    riskLabel: "[from source]",
    askHint: "What is the expense ratio of HDFC Large Cap Fund – Direct Growth?",
    source_url: "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  },
  {
    scheme_id: "hdfc-mid-cap-fund-direct-growth",
    shortName: "HDFC Mid Cap",
    fullName: "HDFC Mid Cap Fund – Direct Growth",
    pillLabel: "Mid Cap",
    category: "Equity · Mid Cap",
    riskLabel: "[from source]",
    askHint: "What is the exit load for HDFC Mid Cap Fund – Direct Growth?",
    source_url: "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
  },
  {
    scheme_id: "hdfc-small-cap-fund-direct-growth",
    shortName: "HDFC Small Cap",
    fullName: "HDFC Small Cap Fund – Direct Growth",
    pillLabel: "Small Cap",
    category: "Equity · Small Cap",
    riskLabel: "[from source]",
    askHint: "What is the minimum SIP amount for HDFC Small Cap Fund – Direct Growth?",
    source_url: "https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth",
  },
  {
    scheme_id: "hdfc-multi-cap-fund-direct-growth",
    shortName: "HDFC Multi Cap",
    fullName: "HDFC Multi Cap Fund – Direct Growth",
    pillLabel: "Multi Cap",
    category: "Equity · Multi Cap",
    riskLabel: "[from source]",
    askHint: "What is the riskometer level of HDFC Multi Cap Fund – Direct Growth?",
    source_url: "https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth",
  },
  {
    scheme_id: "hdfc-silver-etf-fof-direct-growth",
    shortName: "HDFC Silver ETF FoF",
    fullName: "HDFC Silver ETF FoF – Direct Growth",
    pillLabel: "Silver ETF FoF",
    category: "Other · FoF",
    riskLabel: "[from source]",
    askHint: "What is the benchmark of HDFC Silver ETF FoF – Direct Growth?",
    source_url: "https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth",
  },
];

/** Fact-type chips — multi-select; composed with a fund pill into a question. */
export const FACT_CHIPS: Array<{
  id: string;
  label: string;
  /** Phrase used inside a composed "What is the X of …" question */
  phrase: string;
  /** Standalone question when no fund is needed */
  standalone?: string;
}> = [
  { id: "expense", label: "Expense ratio", phrase: "expense ratio" },
  { id: "exit", label: "Exit load", phrase: "exit load" },
  { id: "sip", label: "Minimum SIP", phrase: "minimum SIP amount" },
  { id: "lockin", label: "Lock-in", phrase: "lock-in period" },
  { id: "risk", label: "Riskometer", phrase: "riskometer level" },
  { id: "bench", label: "Benchmark", phrase: "benchmark" },
  {
    id: "statements",
    label: "Statements",
    phrase: "statements",
    standalone:
      "How do I download my capital gains statement for HDFC Mutual Fund?",
  },
];

/** Build the ask input from selected fact ids + optional fund. */
export function composeQuery(
  factIds: string[],
  schemeId: string | null
): string {
  if (factIds.length === 0) return "";

  const facts = FACT_CHIPS.filter((f) => factIds.includes(f.id));
  if (facts.length === 0) return "";

  const onlyStandalone =
    facts.length === 1 && facts[0].standalone && !schemeId;
  if (onlyStandalone) return facts[0].standalone!;

  if (facts.every((f) => f.standalone) && facts.length === 1) {
    return facts[0].standalone!;
  }

  const scheme = SCHEME_DISPLAY.find((s) => s.scheme_id === schemeId);
  const schemeFacts = facts.filter((f) => !f.standalone);
  const phrases = schemeFacts.map((f) => f.phrase);

  if (phrases.length === 0) {
    return facts[0].standalone || "";
  }

  const joined =
    phrases.length === 1
      ? phrases[0]
      : phrases.length === 2
        ? `${phrases[0]} and ${phrases[1]}`
        : `${phrases.slice(0, -1).join(", ")}, and ${phrases[phrases.length - 1]}`;

  if (!scheme) {
    return `What is the ${joined} of `;
  }

  if (phrases.length === 1 && phrases[0] === "lock-in period") {
    return `Does ${scheme.fullName} have a lock-in period?`;
  }

  return `What is the ${joined} of ${scheme.fullName}?`;
}

export interface ExampleCard {
  tag: string;
  question: string;
  factId: string;
}

export const DEFAULT_EXAMPLE_CARDS: ExampleCard[] = [
  {
    tag: "Large Cap · Expense ratio",
    question: "What is the expense ratio of HDFC Large Cap Fund – Direct Growth?",
    factId: "expense",
  },
  {
    tag: "Mid Cap · Exit load",
    question: "What is the exit load for HDFC Mid Cap Fund – Direct Growth?",
    factId: "exit",
  },
  {
    tag: "Small Cap · Min SIP",
    question: "What is the minimum SIP amount for HDFC Small Cap Fund – Direct Growth?",
    factId: "sip",
  },
];

export function formatDisplayDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function citationDomain(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function citationTitle(url: string): string {
  const host = citationDomain(url).toLowerCase();
  if (host.includes("hdfcfund.com") || host.includes("hdfcmutual")) {
    return "HDFC Mutual Fund · official page";
  }
  if (host.includes("amfiindia.com")) {
    return "AMFI · investor education";
  }
  if (host.includes("sebi.gov.in")) {
    return "SEBI · investor education";
  }
  if (host.includes("groww.in")) {
    return "Provided scheme page (Groww corpus)";
  }
  return "Official source";
}
