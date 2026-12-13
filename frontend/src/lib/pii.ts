/** Client-side PII detectors — keep aligned with `src/guardrails/pii.py`. */

const PAN = /\b[A-Z]{5}[0-9]{4}[A-Z]\b/i;
const EMAIL = /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/i;
const AADHAAR = /\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b/;
const PHONE = /(?:(?:\+91|91)[\s-]?)?[6-9]\d{9}\b/;
const OTP =
  /\b(?:otp|one[\s-]?time(?:\s+password)?)(?:[\s:.-]+(?:is|code|no\.?|number|#))?[\s:.-]*\d{4,8}\b/i;
const ACCOUNT = /\b\d{9,18}\b/;

const CHECKS: Array<[string, RegExp]> = [
  ["pan", PAN],
  ["email", EMAIL],
  ["otp", OTP],
  ["phone", PHONE],
  ["aadhaar", AADHAAR],
  ["account", ACCOUNT],
];

export interface PiiScanResult {
  blocked: boolean;
  kinds: string[];
}

export function scanPii(text: string): PiiScanResult {
  if (!text) return { blocked: false, kinds: [] };
  const kinds: string[] = [];
  for (const [kind, pattern] of CHECKS) {
    if (pattern.test(text)) kinds.push(kind);
  }
  return { blocked: kinds.length > 0, kinds };
}

/** Mask PAN / phone / Aadhaar / account digits for safe display. Never echo raw IDs. */
export function maskPiiForDisplay(text: string): string {
  return text
    .replace(PAN, "●●●●●●●●●●")
    .replace(EMAIL, "●●●@●●●.●●●")
    .replace(AADHAAR, "●●●● ●●●● ●●●●")
    .replace(PHONE, "●●●●●●●●●●")
    .replace(OTP, "OTP ●●●●●●")
    .replace(ACCOUNT, "●●●●●●●●●●");
}
