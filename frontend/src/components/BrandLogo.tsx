import React from "react";

interface BrandLogoProps {
  size?: number;
  showWordmark?: boolean;
}

export const BrandLogo: React.FC<BrandLogoProps> = ({ size = 28, showWordmark = true }) => (
  <span className="inline-flex items-center gap-2.5 select-none">
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect width="36" height="36" rx="8" fill="#0C1018" stroke="var(--border-strong)" strokeWidth="1.2" />
      <path
        d="M8.5 12.5V9.5C8.5 8.67 9.17 8 10 8H13M23 8H26C26.83 8 27.5 8.67 27.5 9.5V12.5M27.5 23.5V26.5C27.5 27.33 26.83 28 26 28H23M13 28H10C9.17 28 8.5 27.33 8.5 26.5V23.5"
        stroke="#A4E8C4"
        strokeWidth="1.9"
        strokeLinecap="round"
      />
      <rect x="12.2" y="15" width="2.2" height="6" rx="1.1" fill="#8699CF" />
      <rect x="16.9" y="11.2" width="2.2" height="13.6" rx="1.1" fill="#A4E8C4" />
      <rect x="21.6" y="13.5" width="2.2" height="9" rx="1.1" fill="#8699CF" />
    </svg>
    {showWordmark && (
      <span className="inline-flex items-baseline gap-2">
        <span className="text-[15px] font-bold tracking-tight" style={{ color: "var(--text-primary)" }}>
          LabCue
        </span>
        <span
          className="text-[11px] font-medium tracking-wide uppercase hidden sm:inline"
          style={{ color: "var(--text-muted)" }}
        >
          Studio
        </span>
      </span>
    )}
  </span>
);
