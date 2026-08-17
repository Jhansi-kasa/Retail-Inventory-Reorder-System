import React from 'react';
import {
  LayoutDashboard,
  Store as StoreIcon,
  Package,
  Cpu,
  History,
  BrainCircuit,
  Settings as SettingsIcon,
} from 'lucide-react';

export default function Sidebar({ activeTab, setActiveTab, selectedStoreId, stores = [] }) {
  const navItems = [
    {
      id: 'dashboard',
      label: 'Dashboard',
      icon: LayoutDashboard,
    },
    {
      id: 'inventory',
      label: 'Inventory',
      icon: Package,
    },
    {
      id: 'store-details',
      label: 'Store',
      icon: StoreIcon,
    },
    {
      id: 'store-simulation',
      label: 'Simulation',
      icon: Cpu,
    },
    {
      id: 'history',
      label: 'History',
      icon: History,
    },
    {
      id: 'model-performance',
      label: 'Model',
      icon: BrainCircuit,
    },
  ];

  const effectiveTab = activeTab === 'settings' ? 'inventory' : activeTab;

  return (
    <aside className="w-56 border-r border-border bg-card/60 flex flex-col justify-between shrink-0 min-h-[calc(100vh-3.5rem)]">
      <div className="p-4 space-y-5">
        {/* Navigation Section */}
        <div>
          <p className="px-3 text-[10px] font-semibold tracking-wider text-muted-foreground uppercase mb-2">
            Navigation
          </p>
          <nav className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = effectiveTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`w-full flex items-center gap-3 px-3 py-2 rounded-lg text-left transition-all ${
                    isActive
                      ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30 font-medium shadow-sm'
                      : 'text-muted-foreground hover:text-foreground hover:bg-muted/60 border border-transparent'
                  }`}
                >
                  <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-emerald-600 dark:text-emerald-400' : 'text-muted-foreground'}`} />
                  <div className="text-xs font-medium">{item.label}</div>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Store Quick Selector */}
        {stores.length > 0 && (
          <div className="pt-3 border-t border-border">
            <p className="px-3 text-[10px] font-semibold tracking-wider text-muted-foreground uppercase mb-2">
              Current Store
            </p>
            <div className="px-3 py-2 rounded-lg bg-muted/60 border border-border flex items-center justify-between">
              <div className="flex items-center gap-2">
                <StoreIcon className="w-3.5 h-3.5 text-emerald-500 dark:text-emerald-400" />
                <span className="text-xs font-medium text-foreground">
                  Store #{selectedStoreId || 1}
                </span>
              </div>
              <span className="text-[10px] px-1.5 py-0.5 bg-background text-muted-foreground rounded border border-border">
                Active
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Footer Info */}
      <div className="p-4 border-t border-border text-[11px] text-muted-foreground">
        <p className="font-medium text-foreground/80">Inventory Optimizer</p>
        <p className="text-[10px] text-muted-foreground">Rossmann Network</p>
      </div>
    </aside>
  );
}
