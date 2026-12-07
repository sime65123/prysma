import { useTranslation } from "react-i18next";

/**
 * Un rayon blanc entre dans le prisme et ressort en quatre faisceaux :
 * un par étape du produit (importer, nettoyer, visualiser, modéliser).
 * Le tracé se rejoue toutes les 6 secondes (boucle CSS, voir styles.css) et
 * s'arrête si l'utilisateur demande moins de mouvement.
 */
const BEAMS = [
  { y: 52, color: "var(--beam-1)" },
  { y: 112, color: "var(--beam-2)" },
  { y: 172, color: "var(--beam-3)" },
  { y: 232, color: "var(--beam-4)" },
];

export default function PrismHero() {
  const { t } = useTranslation();
  return (
    <svg className="prism" viewBox="0 0 480 290" role="img" aria-label={t("hero.beamsLabel")}>
      <defs>
        <linearGradient id="prism-fill" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity="0.5" />
          <stop offset="1" stopColor="#fff" stopOpacity="0.08" />
        </linearGradient>
      </defs>
      <path className="beam beam-in" d="M8 168 L128 140" pathLength={1} />
      {BEAMS.map((b, i) => (
        <path key={i} className="beam beam-out" style={{ stroke: b.color, animationDelay: `${0.7 + i * 0.14}s` }} d={`M198 140 L470 ${b.y}`} pathLength={1} />
      ))}
      <path className="prism-body" d="M160 34 78 246H242Z" fill="url(#prism-fill)" />
      <path className="prism-edge" d="M160 34 78 246H242Z" fill="none" />
      <path className="prism-edge prism-shine" d="M160 34 190 112" fill="none" />
    </svg>
  );
}
