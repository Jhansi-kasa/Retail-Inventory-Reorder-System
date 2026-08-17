import React from 'react';
import { Layers, Sun, Moon } from 'lucide-react';

export default function Navbar({ health, onRefreshHealth, isDark, onToggleTheme }) {
  return (
    <header className="h-14 border-b border-border bg-card/80 backdrop-blur-md px-5 flex items-center justify-between sticky top-0 z-30 shrink-0">
      {/* Brand */}
      <div className="flex items-center gap-2.5">
        <img src="/logo.png" alt="Logo" className="w-10 h-10 rounded-full object-cover"/>
       <h1 className="text-base font-semibold text-foreground leading-tight">
          Retail Inventory Reorder Point Optimizer
        </h1>
      </div>

      {/* Right side */}
      <div className="flex items-center gap-3">
        {/* Status indicator */}
        <div
          onClick={onRefreshHealth}
          className="cursor-pointer flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-muted border border-border hover:border-emerald-500/50 transition-colors"
          title="Click to refresh backend status"
        >
          {health?.status === 'ok' ? (
            <>
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
              </span>
              <span className="text-[14px] font-medium text-muted-foreground">
                {health.model_loaded ? 'Online' : 'Standby'}
              </span>
            </>
          ) : (
            <>
              <span className="h-2 w-2 rounded-full bg-amber-400" />
              <span className="text-[11px] font-medium text-amber-500">Connecting…</span>
            </>
          )}
        </div>

        {/* Theme toggle — sun/moon icon only, no label */}
        <button
          onClick={onToggleTheme}
          aria-label="Toggle light/dark mode"
          title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
          className="p-1.5 rounded-md bg-muted border border-border hover:border-emerald-500/50 hover:text-emerald-500 text-muted-foreground transition-colors"
        >
          {isDark ? (
            <Sun className="w-4 h-4" />
          ) : (
            <Moon className="w-4 h-4" />
          )}
        </button>
      </div>
    </header>
  );
}
