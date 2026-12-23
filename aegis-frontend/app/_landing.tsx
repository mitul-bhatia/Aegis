"use client";

import { useState, useEffect } from "react";
// Public showcase data reflects the implemented prototype, not live telemetry.
const AGENTS = [
  { id: "1", color: "var(--agent-finder)", label: "The Finder", role: "Finding Triage", icon: "🔍", desc: "Combines structural code indexing and static-analysis findings to prepare issues for developer review.", model: "Semgrep + structural context" },
  { id: "2", color: "var(--blue)", label: "The Engineer", role: "Patch Generation", icon: "🛠", desc: "Proposes a focused change after a developer approves the finding.", model: "LLM-assisted generation" },
  { id: "3", color: "var(--agent-verifier)", label: "The Reviewer", role: "Patch Review", icon: "✅", desc: "Reviews the proposed patch and checks syntax before it proceeds to pull-request creation.", model: "Review + AST validation" },
  { id: "4", color: "var(--green)", label: "PR Creator", role: "Pull-Request Handoff", icon: "↪", desc: "Opens a GitHub pull request for a human reviewer; it does not claim an automatic merge.", model: "GitHub integration" },
];

const STATS = [
  { num: "4", suffix: "", label: "Implemented Agent Roles", bg: "🤖" },
  { num: "15", suffix: "", label: "Documented Backend Tests", bg: "#" },
  { num: "1.07", suffix: "s", label: "Recorded FastAPI Structural Index Benchmark", bg: "⏱" },
  { num: "6", suffix: "", label: "Backend Test Modules", bg: "🔒" },
];

const HERO_METRICS = [
  { num: "4", suffix: "", label: "Implemented Agent Roles" },
  { num: "6", suffix: "", label: "Backend Test Modules" },
  { num: "15", suffix: "", label: "Documented Backend Tests" },
  { num: "0", suffix: "", label: "Local Sandbox Network" },
];

const STACK = [
  {
    title: "Structural Context", tag: "Implemented", tagColor: "var(--agent-verifier)", tagBg: "var(--green-dim)",
    items: [
      { ok: true, bold: "AST indexing", rest: "— maps Python classes and functions for finding context" },
      { ok: true, bold: "Static analysis", rest: "— findings inform the developer review step" },
    ],
  },
  {
    title: "Local Verification", tag: "Local CLI", tagColor: "var(--blue)", tagBg: "var(--blue-dim)",
    items: [
      { ok: true, bold: "Docker boundary", rest: "— local verification with network disabled" },
      { ok: true, bold: "Restricted container", rest: "— non-root execution and capability restrictions" },
    ],
  },
  {
    title: "Patch Review", tag: "Implemented", tagColor: "var(--blue)", tagBg: "var(--blue-dim)",
    items: [
      { ok: true, bold: "Developer approval", rest: "— the second phase starts after approval" },
      { ok: true, bold: "Pull request", rest: "— proposed changes remain subject to normal review" },
    ],
  },
  {
    title: "Deployment Boundaries", tag: "Scope", tagColor: "var(--amber)", tagBg: "var(--amber-dim)",
    items: [
      { ok: false, bold: "Production hardening", rest: "— deployment configuration and operational validation are separate from the local prototype" },
      { ok: false, bold: "Metrics", rest: "— the public replay does not represent measured production traffic" },
    ],
  },
];

// ── Sub-components ────────────────────────────────────────

function Mono({ children, className = "", style = {} }: { children: React.ReactNode; className?: string; style?: React.CSSProperties }) {
  return (
    <span className={className} style={{ fontFamily: "var(--font-share-tech-mono, monospace)", ...style }}>
      {children}
    </span>
  );
}

function PipelineDemo() {
  const [activeIdx, setActiveIdx] = useState(0);
  const [completed, setCompleted] = useState<number[]>([]);
  useEffect(() => {
    const id = setInterval(() => {
      setActiveIdx((prev) => {
        const next = (prev + 1) % 5;
        if (next === 0) setCompleted([]);
        else setCompleted((c) => [...c, prev]);
        return next;
      });
    }, 1600);
    return () => clearInterval(id);
  }, []);

  const stages = [
    { label: "Finder", color: "var(--agent-finder)", output: "Sample finding prepared for developer review" },
    { label: "Approval", color: "var(--amber)", output: "Illustrative developer approval received" },
    { label: "Engineer", color: "var(--blue)", output: "Sample patch prepared" },
    { label: "Reviewer", color: "var(--agent-verifier)", output: "Illustrative patch review completed" },
    { label: "PR Creator", color: "var(--green)", output: "Sample pull-request handoff · no repository changes" },
  ];

  return (
    <div style={{ border: "1px solid var(--border)", background: "var(--surface)", padding: "24px 20px" }}>
      <Mono style={{ fontSize: 10, color: "var(--muted)", letterSpacing: "0.15em", textTransform: "uppercase", display: "block", textAlign: "center", marginBottom: 20 }}>
        Illustrative workflow — auto-playing sample data
      </Mono>
      <div style={{ display: "flex", alignItems: "center", gap: 0 }}>
        {stages.map((s, i) => {
          const isActive = i === activeIdx;
          const isDone = completed.includes(i);
          return (
            <div key={s.label} style={{ display: "flex", alignItems: "center", flex: 1 }}>
              <div style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
                <div style={{
                  width: 36, height: 36, borderRadius: "50%", border: `1px solid ${isActive || isDone ? s.color : "var(--border)"}`,
                  background: isActive || isDone ? `${s.color}18` : "transparent",
                  display: "flex", alignItems: "center", justifyContent: "center",
                  position: "relative",
                  boxShadow: isActive ? `0 0 12px ${s.color}40` : "none",
                  transition: "all 0.4s",
                }}>
                  {isDone
                    ? <span style={{ color: s.color, fontSize: 14 }}>✓</span>
                    : <span style={{ color: isActive ? s.color : "var(--border)", fontSize: 12 }}>●</span>}
                  {isActive && <span style={{ position: "absolute", inset: -4, borderRadius: "50%", border: `1px solid ${s.color}`, animation: "pulse-ring 1.8s ease-out infinite" }} />}
                </div>
                <Mono style={{ fontSize: 10, color: isActive ? s.color : "var(--muted)", textTransform: "uppercase", letterSpacing: "0.1em" }}>
                  {s.label}
                </Mono>
              </div>
              {i < stages.length - 1 && (
                <div style={{ height: 1, width: 24, flexShrink: 0, background: isDone ? s.color : "var(--border)", transition: "background 0.4s" }} />
              )}
            </div>
          );
        })}
      </div>
      <div style={{ marginTop: 20, padding: "8px 14px", border: "1px solid var(--border)", background: "var(--card)" }}>
        <Mono style={{ fontSize: 11, color: stages[activeIdx].color }}>
          <span style={{ color: "var(--muted)" }}>▶ </span>{stages[activeIdx].output}
        </Mono>
      </div>
    </div>
  );
}

export { AGENTS, STATS, HERO_METRICS, STACK, Mono, PipelineDemo };
