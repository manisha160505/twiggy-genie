const MARKS = {
  veg: { label: "Vegetarian", color: "#0a7d33" },
  egg: { label: "Contains egg", color: "#b07900" },
  nonveg: { label: "Non-vegetarian", color: "#8c2f14" },
};

/** The mark printed on food packets in India: a dot for veg and egg, a triangle for non-veg. */
export function DietMark({ type }: { type: keyof typeof MARKS }) {
  const { label, color } = MARKS[type];
  return (
    <svg role="img" aria-label={label} viewBox="0 0 16 16" className="size-4 shrink-0">
      <title>{label}</title>
      <rect x="1" y="1" width="14" height="14" fill="#fff" stroke={color} strokeWidth="1.6" />
      {type === "nonveg" ? <path d="M8 4.2 12 11.5H4Z" fill={color} /> : <circle cx="8" cy="8" r="3.4" fill={color} />}
    </svg>
  );
}
