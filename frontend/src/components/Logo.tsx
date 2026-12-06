import { useId } from "react";

/** Logo Prysma : un prisme de verre. `size` en pixels. */
export default function Logo({ size = 32 }: { size?: number }) {
  const id = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id={`${id}-f`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#7C5CFF" />
          <stop offset="1" stopColor="#35C6F0" />
        </linearGradient>
      </defs>
      <path d="M32 9 52 49H12Z" fill={`url(#${id}-f)`} fillOpacity="0.9" />
      <path d="M32 9 52 49H12Z" fill="none" stroke="#fff" strokeOpacity="0.65" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M32 9 42 29" stroke="#fff" strokeOpacity="0.55" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}
