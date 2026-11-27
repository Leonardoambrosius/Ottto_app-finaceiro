// Gera os ícones do app a partir do desenho do Otto: node scripts/make-icons.mjs
import sharp from "sharp";
import { mkdirSync } from "node:fs";

const otto = (bg, pad) => {
  const s = 140, inner = s * (1 - pad * 2), off = s * pad;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${s} ${s}">
  <rect width="${s}" height="${s}" fill="${bg}"/>
  <g transform="translate(${off} ${off}) scale(${inner / s})">
    <line x1="70" y1="14" x2="70" y2="30" stroke="#4A4740" stroke-width="5" stroke-linecap="round"/>
    <circle cx="70" cy="12" r="7" fill="#F5B800"/>
    <rect x="16" y="56" width="12" height="24" rx="6" fill="#4A4740"/>
    <rect x="112" y="56" width="12" height="24" rx="6" fill="#4A4740"/>
    <rect x="24" y="30" width="92" height="80" rx="30" fill="#5B5850"/>
    <rect x="34" y="40" width="72" height="60" rx="20" fill="#1D1C1A"/>
    <path d="M48 68 Q56 58 64 68" stroke="#FFD23F" stroke-width="6" fill="none" stroke-linecap="round"/>
    <path d="M76 68 Q84 58 92 68" stroke="#FFD23F" stroke-width="6" fill="none" stroke-linecap="round"/>
    <path d="M58 80 Q70 92 82 80" stroke="#FFD23F" stroke-width="5" fill="none" stroke-linecap="round"/>
  </g></svg>`;
};

mkdirSync("public/icons", { recursive: true });
const jobs = [
  ["icon-192.png", 192, otto("#FFE9A8", 0.08)],
  ["icon-512.png", 512, otto("#FFE9A8", 0.08)],
  ["icon-maskable-512.png", 512, otto("#FFE9A8", 0.2)],
  ["apple-touch-icon.png", 180, otto("#FFE9A8", 0.12)],
];
for (const [name, size, svg] of jobs) {
  await sharp(Buffer.from(svg)).resize(size, size).png().toFile(`public/icons/${name}`);
}
await sharp(Buffer.from(otto("#FFE9A8", 0.05))).resize(48, 48).png().toFile("src/app/icon.png");
console.log("ícones gerados");
