import type { Mood } from "@/lib/types";

const LABELS: Record<Mood, string> = {
  normal: "Otto",
  feliz: "Otto feliz",
  pensando: "Otto pensando",
  preocupado: "Otto preocupado",
  comemorando: "Otto comemorando",
  ouvindo: "Otto ouvindo",
  acenando: "Otto acenando",
  dormindo: "Otto dormindo",
};

const Y = "#FFD23F";
const happyEyes = (
  <>
    <path d="M48 68 Q56 58 64 68" stroke={Y} strokeWidth="6" fill="none" strokeLinecap="round" />
    <path d="M76 68 Q84 58 92 68" stroke={Y} strokeWidth="6" fill="none" strokeLinecap="round" />
  </>
);

function Face({ mood }: { mood: Mood }) {
  switch (mood) {
    case "feliz":
      return (
        <>
          {happyEyes}
          <path d="M58 80 Q70 92 82 80" stroke={Y} strokeWidth="5" fill="none" strokeLinecap="round" />
        </>
      );
    case "pensando":
      return (
        <>
          <circle cx="61" cy="62" r="7" fill={Y} />
          <circle cx="89" cy="62" r="7" fill={Y} />
          <path d="M64 85 L78 83" stroke={Y} strokeWidth="5" fill="none" strokeLinecap="round" />
          {[
            [116, 26, 4, "0s"],
            [126, 16, 5, "0.25s"],
            [134, 5, 4, "0.5s"],
          ].map(([cx, cy, r, begin]) => (
            <circle key={String(cx)} cx={cx} cy={cy} r={r} fill="#B8AE9C">
              <animate attributeName="opacity" values="0.2;1;0.2" dur="1.4s" begin={String(begin)} repeatCount="indefinite" />
            </circle>
          ))}
        </>
      );
    case "preocupado":
      return (
        <>
          <path d="M46 54 L62 58" stroke={Y} strokeWidth="4" strokeLinecap="round" />
          <path d="M94 54 L78 58" stroke={Y} strokeWidth="4" strokeLinecap="round" />
          <circle cx="56" cy="68" r="6.5" fill={Y} />
          <circle cx="84" cy="68" r="6.5" fill={Y} />
          <path d="M58 87 Q62 82 66 87 Q70 92 74 87 Q78 82 82 87" stroke={Y} strokeWidth="4" fill="none" strokeLinecap="round" />
          <path d="M118 38 Q124 48 118 52 Q112 48 118 38 Z" fill="#6FB7E8" />
        </>
      );
    case "comemorando":
      return (
        <>
          {happyEyes}
          <path d="M58 78 Q70 96 82 78 Z" fill={Y} />
          <rect x="8" y="22" width="7" height="7" rx="1.5" fill="#E07A2E" transform="rotate(20 11 25)" />
          <rect x="122" y="96" width="7" height="7" rx="1.5" fill="#4CAF7A" transform="rotate(-15 125 99)" />
          <rect x="10" y="100" width="6" height="6" rx="1.5" fill="#F5B800" />
          <circle cx="128" cy="40" r="4" fill="#6FB7E8" />
          <path d="M100 14 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3 Z" fill="#F5B800">
            <animate attributeName="opacity" values="1;0.2;1" dur="1s" repeatCount="indefinite" />
          </path>
          <path d="M30 6 l2 5 5 2 -5 2 -2 5 -2 -5 -5 -2 5 -2 Z" fill="#E07A2E">
            <animate attributeName="opacity" values="0.2;1;0.2" dur="1s" repeatCount="indefinite" />
          </path>
        </>
      );
    case "ouvindo":
      return (
        <>
          <circle cx="56" cy="66" r="9" fill={Y} />
          <circle cx="84" cy="66" r="9" fill={Y} />
          <ellipse cx="70" cy="86" rx="5" ry="4" fill={Y} />
          <path d="M128 58 Q133 68 128 78" stroke="#E07A2E" strokeWidth="3.5" fill="none" strokeLinecap="round">
            <animate attributeName="opacity" values="0.2;1;0.2" dur="1.1s" repeatCount="indefinite" />
          </path>
          <path d="M134 52 Q141 68 134 84" stroke="#E07A2E" strokeWidth="3.5" fill="none" strokeLinecap="round">
            <animate attributeName="opacity" values="0.2;1;0.2" dur="1.1s" begin="0.3s" repeatCount="indefinite" />
          </path>
        </>
      );
    case "acenando":
      return (
        <>
          <path d="M48 68 Q56 58 64 68" stroke={Y} strokeWidth="6" fill="none" strokeLinecap="round" />
          <ellipse cx="84" cy="66" rx="8" ry="8" fill={Y} />
          <path d="M58 80 Q70 92 82 80" stroke={Y} strokeWidth="5" fill="none" strokeLinecap="round" />
          <g>
            <animateTransform attributeName="transform" type="rotate" values="-12 120 70;14 120 70;-12 120 70" dur="0.9s" repeatCount="indefinite" />
            <rect x="117" y="44" width="7" height="26" rx="3.5" fill="#4A4740" />
            <circle cx="120.5" cy="40" r="9" fill="#5B5850" />
          </g>
        </>
      );
    case "dormindo":
      return (
        <>
          <path d="M48 68 Q56 74 64 68" stroke="#C9A93A" strokeWidth="5" fill="none" strokeLinecap="round" />
          <path d="M76 68 Q84 74 92 68" stroke="#C9A93A" strokeWidth="5" fill="none" strokeLinecap="round" />
          <path d="M65 86 L75 86" stroke="#C9A93A" strokeWidth="4" strokeLinecap="round" />
        </>
      );
    default:
      return (
        <>
          {[56, 84].map((cx) => (
            <ellipse key={cx} cx={cx} cy="66" rx="8" ry="8" fill={Y}>
              <animate attributeName="ry" values="8;8;1;8" keyTimes="0;0.93;0.965;1" dur="4.5s" repeatCount="indefinite" />
            </ellipse>
          ))}
          <path d="M60 82 Q70 90 80 82" stroke={Y} strokeWidth="5" fill="none" strokeLinecap="round" />
        </>
      );
  }
}

export function Otto({ mood = "normal", size = 140, decorative = false }: { mood?: Mood; size?: number; decorative?: boolean }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 140 140"
      {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": LABELS[mood] })}
    >
      <g>
        <animateTransform attributeName="transform" type="translate" values="0 0;0 -4;0 0" dur="4s" repeatCount="indefinite" />
        <line x1="70" y1="14" x2="70" y2="30" stroke="#4A4740" strokeWidth="5" strokeLinecap="round" />
        <circle cx="70" cy="12" r="7" fill={mood === "dormindo" ? "#8B8172" : "#F5B800"} />
        <rect x="16" y="56" width="12" height="24" rx="6" fill="#4A4740" />
        <rect x="112" y="56" width="12" height="24" rx="6" fill="#4A4740" />
        <rect x="24" y="30" width="92" height="80" rx="30" fill="#5B5850" />
        <rect x="34" y="40" width="72" height="60" rx="20" fill="#1D1C1A" />
        <Face mood={mood} />
      </g>
    </svg>
  );
}

/** Otto num círculo amarelo com o balão de fala embaixo. */
export function OttoSays({ mood, children, size = 140 }: { mood: Mood; children: React.ReactNode; size?: number }) {
  return (
    <div className="flex flex-col items-center gap-4 pt-2">
      <div
        className="flex items-center justify-center rounded-full bg-sun-soft"
        style={{ width: size + 30, height: size + 30 }}
      >
        <Otto mood={mood} size={size} />
      </div>
      <div className="card max-w-[440px] px-5 py-4 text-center" aria-live="polite">
        <p className="text-[19px] font-semibold leading-snug">{children}</p>
      </div>
    </div>
  );
}
