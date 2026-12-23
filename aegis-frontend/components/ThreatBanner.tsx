"use client";

const THREATS = [
  { id: "FINDER", msg: "Example finding prepared for review" },
  { id: "APPROVAL", msg: "Illustrative developer approval" },
  { id: "ENGINEER", msg: "Sample patch prepared" },
  { id: "REVIEWER", msg: "Illustrative patch review" },
  { id: "PR CREATOR", msg: "Example pull-request handoff" },
];

// Duplicate for seamless loop
const ALL = [...THREATS, ...THREATS];

export function ThreatBanner() {
  return (
    <div
      style={{
        background: "var(--red-dim)",
        borderBottom: "1px solid rgba(255,43,74,0.25)",
      }}
      className="flex items-center gap-0 overflow-hidden h-9 z-10 relative"
    >
      {/* Label */}
      <div
        style={{
          fontFamily: "var(--font-share-tech-mono, monospace)",
          fontSize: "10px",
          color: "var(--red)",
          letterSpacing: "0.2em",
          border: "none",
          borderRight: "1px solid rgba(255,43,74,0.25)",
          whiteSpace: "nowrap",
          flexShrink: 0,
          padding: "0 16px",
          height: "100%",
          display: "flex",
          alignItems: "center",
        }}
      >
        ▸ SAMPLE DATA — NOT LIVE
      </div>

      {/* Marquee track */}
      <div className="flex-1 overflow-hidden relative">
        {/* Fade edges */}
        <div className="pointer-events-none absolute left-0 top-0 h-full w-16 z-10"
          style={{ background: "linear-gradient(to right, var(--red-dim), transparent)" }} />
        <div className="pointer-events-none absolute right-0 top-0 h-full w-16 z-10"
          style={{ background: "linear-gradient(to left, var(--red-dim), transparent)" }} />

        <div
          className="flex gap-[60px] whitespace-nowrap"
          style={{ animation: "marquee 32s linear infinite" }}
        >
          {ALL.map((item, i) => (
            <span
              key={i}
              style={{
                fontFamily: "var(--font-share-tech-mono, monospace)",
                fontSize: "11px",
                color: "rgba(255,43,74,0.65)",
                letterSpacing: "0.06em",
              }}
            >
              <span style={{ color: "var(--red)", marginRight: "6px" }}>
                {item.id}
              </span>
              {item.msg}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
