/**
 * Fond animé : des halos de couleur qui dérivent lentement et quelques éclats
 * de prisme qui flottent. Tout est en CSS (transform uniquement, donc fluide) et
 * s'immobilise si l'utilisateur demande moins de mouvement.
 */
const SHARDS = [
  { x: "8%", y: "72%", s: 74, d: 0, t: 26, r: -12 },
  { x: "22%", y: "18%", s: 38, d: -6, t: 21, r: 18 },
  { x: "46%", y: "86%", s: 52, d: -11, t: 29, r: 7 },
  { x: "63%", y: "10%", s: 88, d: -3, t: 33, r: -25 },
  { x: "81%", y: "58%", s: 44, d: -14, t: 24, r: 30 },
  { x: "92%", y: "24%", s: 30, d: -8, t: 19, r: -6 },
  { x: "34%", y: "48%", s: 26, d: -17, t: 23, r: 14 },
];

export default function Background() {
  return (
    <div className="bg" aria-hidden="true">
      <span className="orb orb-a" />
      <span className="orb orb-b" />
      <span className="orb orb-c" />
      <span className="orb orb-d" />
      <span className="ribbon" />
      {SHARDS.map((sh, i) => (
        <svg
          key={i}
          className="shard"
          viewBox="0 0 40 40"
          style={
            {
              left: sh.x,
              top: sh.y,
              width: sh.s,
              height: sh.s,
              animationDuration: `${sh.t}s`,
              animationDelay: `${sh.d}s`,
              "--r": `${sh.r}deg`,
            } as React.CSSProperties
          }
        >
          <path d="M20 3 37 35H3Z" />
        </svg>
      ))}
    </div>
  );
}
