import { LEVELS } from "../utils.js";

export default function RiskBar({ milesByLevel }) {
  const total = LEVELS.reduce((s, l) => s + milesByLevel[l.key], 0) || 1;
  return (
    <div className="riskbar" role="img" aria-label="Miles by risk level">
      {LEVELS.map((l) => (
        milesByLevel[l.key] > 0 && (
          <span key={l.key} style={{ width: `${(milesByLevel[l.key] / total) * 100}%`, background: l.color }}
                title={`${l.label}: ${Math.round(milesByLevel[l.key])} mi`} />
        )
      ))}
    </div>
  );
}
