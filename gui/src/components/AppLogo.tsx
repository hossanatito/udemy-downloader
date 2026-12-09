import { useId } from "react";

/** The bespoke YouDemall Offline brand mark: crisp at 24px in the header and 48px in About. */
export function AppLogo({ size = 28, className = "" }: { size?: number; className?: string }) {
  const id = useId();
  const bgId = `${id}-bg`;
  const trayId = `${id}-tray`;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 256 256"
      fill="none"
      aria-hidden="true"
      className={`shrink-0 ${className}`}
    >
      <defs>
        <linearGradient id={bgId} x1="24" y1="16" x2="232" y2="240" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0f966a" />
          <stop offset="55%" stopColor="#047857" />
          <stop offset="100%" stopColor="#065f46" />
        </linearGradient>
        <linearGradient id={trayId} x1="56" y1="182" x2="200" y2="204" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#f0fdf4" />
          <stop offset="100%" stopColor="#a7f3d0" />
        </linearGradient>
      </defs>
      <rect width="256" height="256" rx="56" fill={`url(#${bgId})`} />
      <rect x="3" y="3" width="250" height="250" rx="53" stroke="#ffffff" strokeOpacity="0.16" strokeWidth="2" />
      <rect x="84" y="46" width="88" height="10" rx="5" fill="#a7f3d0" fillOpacity="0.42" />
      <path
        d="M78 100L128 148L178 100"
        stroke="#fafafa"
        strokeWidth="20"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M128 80V146" stroke="#fafafa" strokeWidth="20" strokeLinecap="round" />
      <rect x="58" y="180" width="140" height="22" rx="11" fill={`url(#${trayId})`} />
    </svg>
  );
}
