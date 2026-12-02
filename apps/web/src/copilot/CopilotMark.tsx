import { useId } from "react";

export type IconProps = { size?: number; className?: string; "aria-hidden"?: boolean };

/** Copilot's mark: a four-point sparkle with a brand-to-blue gradient (replaces the generic robot icon). */
export function CopilotMark({ size = 16, className, "aria-hidden": hidden = true }: IconProps) {
  const id = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden={hidden} focusable="false">
      <defs>
        <linearGradient id={id} x1="3" y1="21" x2="21" y2="3" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FF5B1F" />
          <stop offset="0.55" stopColor="#B05CF0" />
          <stop offset="1" stopColor="#4C8DFF" />
        </linearGradient>
      </defs>
      <path fill={`url(#${id})`} d="M12 2c0 5.52 4.48 10 10 10-5.52 0-10 4.48-10 10 0-5.52-4.48-10-10-10 5.52 0 10-4.48 10-10Z" />
    </svg>
  );
}
