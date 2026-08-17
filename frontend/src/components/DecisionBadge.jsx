import React from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';

export default function DecisionBadge({ decision, size = 'md' }) {
  const isReorder = decision === 'REORDER';

  const sizeClasses = {
    sm: 'text-[11px] px-2 py-0.5 gap-1',
    md: 'text-xs px-3 py-1 gap-1.5',
    lg: 'text-sm px-4 py-2 gap-2 font-semibold',
  };

  if (isReorder) {
    return (
      <span
        className={`inline-flex items-center rounded-full bg-rose-500/15 border border-rose-500/30 text-rose-400 font-medium ${
          sizeClasses[size] || sizeClasses.md
        }`}
      >
        <AlertTriangle className={size === 'lg' ? 'w-4 h-4' : 'w-3.5 h-3.5'} />
        <span>REORDER</span>
      </span>
    );
  }

  return (
    <span
      className={`inline-flex items-center rounded-full bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 font-medium ${
        sizeClasses[size] || sizeClasses.md
      }`}
    >
      <CheckCircle2 className={size === 'lg' ? 'w-4 h-4' : 'w-3.5 h-3.5'} />
      <span>OK</span>
    </span>
  );
}
