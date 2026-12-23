"use client";

import React, { useState, useEffect, useRef } from "react";

// This is an illustrative walkthrough only. No backend request is performed.
const LOGS = [
  { agent: "FINDER", agClass: "agent-d", text: "Sample finding indexed and queued for developer review.", status: "FOUND", statusClass: "status-warn" },
  { agent: "APPROVAL", agClass: "agent-s", text: "Illustrative developer approval received.", status: "READY", statusClass: "status-ok" },
  { agent: "ENGINEER", agClass: "agent-b", text: "Sample patch prepared for review.", status: "PATCHING", statusClass: "status-info" },
  { agent: "REVIEWER", agClass: "agent-c", text: "Illustrative review completed.", status: "REVIEWED", statusClass: "status-ok" },
  { agent: "PR CREATOR", agClass: "agent-b", text: "Sample pull-request handoff; no actual repository was changed.", status: "SAMPLE", statusClass: "status-info" },
];

const agentColors: Record<string, string> = {
  "agent-s": "#5A7A94",
  "agent-a": "#FF2B4A",
  "agent-b": "#4CB8FF",
  "agent-c": "#FFB800",
  "agent-d": "#E8C95A",
};

const statusColors: Record<string, { bg: string; color: string }> = {
  "status-ok":   { bg: "rgba(47,180,143,0.12)",   color: "#2FB48F" },
  "status-warn": { bg: "rgba(255,184,0,0.12)",    color: "#FFB800" },
  "status-crit": { bg: "rgba(255,43,74,0.15)",    color: "#FF2B4A" },
  "status-info": { bg: "rgba(76,184,255,0.12)",   color: "#4CB8FF" },
};

export function SwarmTerminal() {
  const [lines, setLines] = useState<typeof LOGS>([]);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let index = 0;
    const interval = setInterval(() => {
      setLines(LOGS.slice(0, index + 1));
      index = (index + 1) % (LOGS.length + 1);
    }, 1100);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [lines]);

  return (
    <div className="aegis-terminal overflow-hidden" style={{ border: "1px solid var(--border)" }}>
      {/* Header */}
      <div style={{
        display: "flex", alignItems: "center", justifyContent: "space-between",
        padding: "10px 16px",
        borderBottom: "1px solid var(--border)",
        background: "rgba(17,24,32,0.8)",
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
          <span style={{ width: 6, height: 6, borderRadius: "50%", background: "#2FB48F", display: "inline-block", animation: "pulse 2s infinite" }} />
          <span style={{ fontFamily: "var(--font-share-tech-mono)", fontSize: "11px", color: "var(--muted)", letterSpacing: "0.15em", textTransform: "uppercase" }}>
            ILLUSTRATIVE AGENT ACTIVITY — NOT LIVE
          </span>
        </div>
        <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
          <span style={{ fontFamily: "var(--font-share-tech-mono)", fontSize: "10px", color: "var(--muted)" }}>
            SAMPLE REPLAY
          </span>
        </div>
      </div>

      {/* Log lines */}
      <div ref={scrollRef} style={{ maxHeight: "260px", overflowY: "auto", padding: 0 }}>
        {lines.map((line, i) => {
          const agColor = agentColors[line.agClass] ?? "#5A7A94";
          const sc = statusColors[line.statusClass] ?? { bg: "rgba(255,255,255,0.05)", color: "#5A7A94" };
          return (
            <div key={i} style={{
              display: "flex", alignItems: "flex-start", gap: 14,
              padding: "10px 16px",
              borderBottom: "1px solid rgba(30,45,61,0.4)",
              fontFamily: "var(--font-share-tech-mono)",
              fontSize: "12px",
              animation: "fadeInUp 0.3s ease both",
            }}>
              <span style={{ color: "var(--muted)", whiteSpace: "nowrap", minWidth: 60 }}>
                {String(i + 1).padStart(2, "0")}
              </span>
              <span style={{
                minWidth: 90, fontSize: "10px", letterSpacing: "0.1em",
                textTransform: "uppercase", padding: "2px 8px", textAlign: "center",
                background: `${agColor}18`, color: agColor,
              }}>
                {line.agent}
              </span>
              <span style={{ color: "var(--foreground)", flex: 1, lineHeight: 1.5 }}>
                {line.text}
              </span>
              <span style={{
                fontSize: "10px", letterSpacing: "0.1em", textTransform: "uppercase",
                padding: "2px 10px", whiteSpace: "nowrap",
                background: sc.bg, color: sc.color,
              }}>
                {line.status}
              </span>
            </div>
          );
        })}
        {/* Blinking cursor */}
        <div style={{ padding: "10px 16px", fontFamily: "var(--font-share-tech-mono)", fontSize: "12px", color: "var(--muted)" }}>
          <span style={{ animation: "cursor-blink 1s step-end infinite", display: "inline-block", background: "#2FB48F", width: 8, height: 14, verticalAlign: "text-bottom" }} />
        </div>
      </div>
    </div>
  );
}
