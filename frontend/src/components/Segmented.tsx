import { useEffect, useRef, type CSSProperties, type ReactNode } from "react";

export interface SegOption<T extends string> {
  value: T;
  label: string; // texte lu par les lecteurs d'écran et affiché en infobulle
  content: ReactNode;
}

/**
 * Sélecteur à pastille de verre, façon onglets iOS : la pastille glisse avec un
 * léger rebond et se compresse brièvement pendant le déplacement.
 * L'orientation (horizontale ou verticale) est gérée en CSS (`.seg` / barre réduite).
 */
export default function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: SegOption<T>[];
  value: T;
  onChange: (value: T) => void;
  label: string;
}) {
  const index = Math.max(0, options.findIndex((o) => o.value === value));
  const previous = useRef(index);
  const moved = previous.current !== index;
  useEffect(() => {
    previous.current = index;
  }, [index]);

  const style = { "--n": options.length, "--i": index } as CSSProperties;

  return (
    <div className="seg" role="group" aria-label={label} style={style}>
      <span className="seg-thumb" aria-hidden="true">
        {/* La clé relance l'animation de compression à chaque changement. */}
        <span key={index} className={moved ? "seg-thumb-in squash" : "seg-thumb-in"} />
      </span>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={o.value === value} aria-label={o.label} title={o.label} onClick={() => onChange(o.value)}>
          {o.content}
        </button>
      ))}
    </div>
  );
}
