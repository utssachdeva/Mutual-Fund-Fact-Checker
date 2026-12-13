/** Decorative rising-line + sunrise motif for the hero (hope accent). */
export function RisingLine() {
  return (
    <div className="ff-hero-visual" aria-hidden="true">
      <svg
        className="ff-rising-svg"
        viewBox="0 0 320 200"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <linearGradient id="ff-grid" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--ff-primary)" stopOpacity="0.06" />
            <stop offset="100%" stopColor="var(--ff-primary)" stopOpacity="0" />
          </linearGradient>
          <radialGradient id="ff-sun" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="var(--ff-sunrise)" stopOpacity="0.55" />
            <stop offset="100%" stopColor="var(--ff-sunrise)" stopOpacity="0" />
          </radialGradient>
        </defs>
        {/* faint grid */}
        {Array.from({ length: 6 }).map((_, i) => (
          <line
            key={`h-${i}`}
            x1="24"
            y1={32 + i * 28}
            x2="296"
            y2={32 + i * 28}
            stroke="var(--ff-border)"
            strokeWidth="1"
          />
        ))}
        {Array.from({ length: 5 }).map((_, i) => (
          <line
            key={`v-${i}`}
            x1={40 + i * 56}
            y1="24"
            x2={40 + i * 56}
            y2="176"
            stroke="var(--ff-border)"
            strokeWidth="1"
          />
        ))}
        <rect x="24" y="24" width="272" height="152" fill="url(#ff-grid)" />
        <path
          className="ff-rising-path"
          d="M36 148 C 80 140, 100 118, 130 108 C 160 98, 175 92, 200 78 C 225 64, 245 52, 278 40"
          stroke="var(--ff-primary)"
          strokeWidth="2.5"
          strokeLinecap="round"
          fill="none"
        />
        {[
          [36, 148],
          [100, 118],
          [160, 96],
          [220, 66],
        ].map(([cx, cy], i) => (
          <circle
            key={i}
            cx={cx}
            cy={cy}
            r="4"
            fill="var(--ff-surface)"
            stroke="var(--ff-primary)"
            strokeWidth="2"
          />
        ))}
        <circle cx="278" cy="40" r="22" fill="url(#ff-sun)" />
        <circle cx="278" cy="40" r="7" fill="var(--ff-sunrise)" />
      </svg>
      <div className="ff-hero-float">
        <span className="ff-hero-float-dot" />
        Source verified: Official and provided scheme documents
      </div>
    </div>
  );
}
