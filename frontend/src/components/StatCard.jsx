import React from 'react';

export default function StatCard({
  title,
  value,
  subtext,
  icon: Icon,
  trend,
  color = 'emerald',
}) {
  const colorMap = {
    emerald: {
      border: 'border-emerald-500/20',
      iconBg: 'bg-emerald-500/10 text-emerald-500 dark:text-emerald-400',
      text: 'text-emerald-600 dark:text-emerald-400',
    },
    amber: {
      border: 'border-amber-500/20',
      iconBg: 'bg-amber-500/10 text-amber-500 dark:text-amber-400',
      text: 'text-amber-600 dark:text-amber-400',
    },
    sky: {
      border: 'border-sky-500/20',
      iconBg: 'bg-sky-500/10 text-sky-500 dark:text-sky-400',
      text: 'text-sky-600 dark:text-sky-400',
    },
    rose: {
      border: 'border-rose-500/20',
      iconBg: 'bg-rose-500/10 text-rose-500 dark:text-rose-400',
      text: 'text-rose-600 dark:text-rose-400',
    },
    indigo: {
      border: 'border-indigo-500/20',
      iconBg: 'bg-indigo-500/10 text-indigo-500 dark:text-indigo-400',
      text: 'text-indigo-600 dark:text-indigo-400',
    },
  };

  const scheme = colorMap[color] || colorMap.emerald;

  return (
    <div className={`p-5 rounded-xl bg-card border ${scheme.border} relative overflow-hidden shadow-sm`}>
      <div className="flex items-center justify-between">
        <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">{title}</p>
        {Icon && (
          <div className={`p-2 rounded-lg ${scheme.iconBg}`}>
            <Icon className="w-4 h-4" />
          </div>
        )}
      </div>

      <div className="mt-3">
        <div className="text-2xl font-bold text-foreground tracking-tight">{value}</div>
        {subtext && (
          <p className="text-xs text-muted-foreground mt-1 flex items-center gap-1.5">
            {trend && <span className={`font-semibold ${scheme.text}`}>{trend}</span>}
            <span>{subtext}</span>
          </p>
        )}
      </div>
    </div>
  );
}
