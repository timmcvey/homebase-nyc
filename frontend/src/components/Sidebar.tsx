"use client";

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="sidebar__section">
        <h2 className="sidebar__section-title">Preferences</h2>
        <p style={{ color: "var(--text-secondary)", fontSize: "14px" }}>
          Set your neighborhood preferences to score and rank all NYC
          neighborhoods.
        </p>
      </div>
      <div className="sidebar__section">
        <h2 className="sidebar__section-title">Top Neighborhoods</h2>
        <p style={{ color: "var(--text-muted)", fontSize: "13px" }}>
          Adjust preferences above to see ranked results.
        </p>
      </div>
    </aside>
  );
}
