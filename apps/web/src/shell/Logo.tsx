/** Proof cube (docs/landing/brand-plan.md): isometric cube outline with a check on its front face. */
export function ProofCube({ className = "size-5" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden className={className}>
      <path d="M12 2.5 20.5 7.25v9.5L12 21.5l-8.5-4.75v-9.5Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <path d="M3.5 7.25 12 12l8.5-4.75M12 12v9.5" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <path d="m5.9 13.4 1.9 2.3 2.9-4.3" stroke="var(--color-brand-300)" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
