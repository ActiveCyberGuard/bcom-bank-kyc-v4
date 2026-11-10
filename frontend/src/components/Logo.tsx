export function Logo({ size = 36, text = true, light = false }: { size?: number; text?: boolean; light?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden>
        <defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#4f7bff" /><stop offset="1" stopColor="#14307a" /></linearGradient></defs>
        <path d="M32 4 56 13v18c0 15-10 25-24 29C18 56 8 46 8 31V13z" fill="url(#lg)" />
        <path d="M22 20h12a7 7 0 0 1 3 13 7 7 0 0 1-3 13H22z M29 26v6h5a3 3 0 0 0 0-6z M29 38v6h6a3 3 0 0 0 0-6z" fill="#fff" fillRule="evenodd" />
        <circle cx="46" cy="22" r="3.2" fill="#22d3ee" />
      </svg>
      {text && (
        <div className="leading-tight">
          <div className={`text-[15px] font-bold tracking-tight ${light ? "text-white" : "text-navy-900 dark:text-white"}`}>BCom Bank PLC</div>
          <div className={`text-[10px] font-medium uppercase tracking-[.18em] ${light ? "text-accent-300" : "text-royal-600 dark:text-accent-400"}`}>Digital KYC</div>
        </div>
      )}
    </div>
  );
}
