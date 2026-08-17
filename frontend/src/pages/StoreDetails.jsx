import React, { useState, useEffect } from 'react';
import {
  Store as StoreIcon,
  Package,
  Clock,
  PlayCircle,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  Search,
  ArrowRight,
  HelpCircle,
  Layers,
  ShieldCheck,
  Cpu,
  BarChart3,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
  ReferenceLine,
} from 'recharts';
import api from '../services/api';
import DecisionBadge from '../components/DecisionBadge';
import LoadingSpinner from '../components/LoadingSpinner';
import ErrorAlert from '../components/ErrorAlert';

const tooltipStyle = {
  backgroundColor: 'hsl(var(--card))',
  borderColor: 'hsl(var(--border))',
  color: 'hsl(var(--card-foreground))',
  borderRadius: '8px',
  fontSize: '12px',
};

export default function StoreDetails({
  selectedStoreId,
  onSelectStore,
  onNavigateToInventory,
  onNavigateToSimulation,
  onNavigateToHistory,
  stores = [],
}) {
  const [loading, setLoading] = useState(true);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setError] = useState(null);
  const [evaluationSuccess, setEvaluationSuccess] = useState(null);

  const [storeMeta, setStoreMeta] = useState(null);
  const [inventoryConfig, setInventoryConfig] = useState(null);
  const [recommendation, setRecommendation] = useState(null);
  const [stockHistory, setStockHistory] = useState([]);
  const [recentHistory, setRecentHistory] = useState([]);
  const [storeSearchQuery, setStoreSearchQuery] = useState('');
  const [showHowItWorks, setShowHowItWorks] = useState(false);

  // Simulation state (read-only on this page — full simulation on dedicated page)
  const [simulationState, setSimulationState] = useState(null);

  const fetchStoreData = async (storeId) => {
    try {
      setLoading(true);
      setError(null);
      setEvaluationSuccess(null);

      const [meta] = await Promise.all([api.getStore(storeId)]);
      setStoreMeta(meta);

      // Inventory config
      try {
        const inv = await api.getStoreInventory(storeId);
        setInventoryConfig(inv);
      } catch { setInventoryConfig(null); }

      // Latest recommendation
      try {
        const rec = await api.getLatestStoreRecommendation(storeId);
        setRecommendation(rec);
      } catch { setRecommendation(null); }

      // Recent 5 evaluations
      try {
        const recs = await api.getStoreRecommendationsHistory(storeId, 5);
        setRecentHistory(recs || []);
      } catch { setRecentHistory([]); }

      // Simulation state (for stock values)
      try {
        const sim = await api.getStoreSimulation(storeId);
        setSimulationState(sim);
      } catch { setSimulationState(null); }

      // Single-day current stock & target parameters for bar chart
      try {
        const inv = await api.getStoreInventory(storeId).catch(() => null);
        const sim = await api.getStoreSimulation(storeId).catch(() => null);
        const rec = await api.getLatestStoreRecommendation(storeId).catch(() => null);

        const cur = Math.round(sim?.current_stock ?? inv?.current_inventory ?? 0);
        const inc = Math.round(sim?.incoming_stock ?? inv?.on_order_inventory ?? 0);
        const rop = Math.round(rec?.reorder_point ?? sim?.reorder_point ?? 0);
        const tgt = Math.round(rec?.target_stock ?? sim?.target_stock ?? 0);

        setStockHistory([
          {
            label: 'Current Status',
            'Current Stock': cur,
            'Reorder Level': rop,
            'Target Stock': tgt,
            'Incoming Stock': inc,
          },
        ]);
      } catch {
        setStockHistory([]);
      }

    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error loading store');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedStoreId) fetchStoreData(selectedStoreId);
  }, [selectedStoreId]);

  const handleEvaluate = async () => {
    if (evaluating) return;
    try {
      setEvaluating(true);
      setError(null);
      setEvaluationSuccess(null);

      const newRec = await api.evaluateStoreRecommendation(selectedStoreId);
      setRecommendation(newRec);

      try {
        const updated = await api.getStoreRecommendationsHistory(selectedStoreId, 5);
        setRecentHistory(updated || []);
      } catch { /* ignore */ }

      setEvaluationSuccess(`Evaluated at ${new Date(newRec.created_at).toLocaleTimeString()}.`);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Evaluation failed.');
    } finally {
      setEvaluating(false);
    }
  };

  const handleStoreChange = (e) => onSelectStore(parseInt(e.target.value, 10));

  const filteredStores = stores.filter((s) => {
    if (!storeSearchQuery) return true;
    const q = storeSearchQuery.toLowerCase();
    return s.store_id.toString().includes(q) || s.store_type.toLowerCase().includes(q);
  });

  // Stock values — single source of truth
  const currentStock = simulationState
    ? simulationState.current_stock
    : (inventoryConfig?.current_inventory ?? 0);
  const incomingStock = simulationState
    ? simulationState.incoming_stock
    : (inventoryConfig?.on_order_inventory ?? 0);

  const reorderLevel = recommendation?.reorder_point ?? simulationState?.reorder_point ?? 0;
  const targetStock = recommendation?.target_stock ?? simulationState?.target_stock ?? 0;
  const orderUnits = recommendation?.recommended_order_qty ?? 0;
  const decision = recommendation?.decision ?? simulationState?.decision ?? null;

  const isReorder = decision === 'REORDER';

  if (loading && !evaluating) {
    return <LoadingSpinner message={`Loading store #${selectedStoreId}...`} />;
  }

  return (
    <div className="space-y-5 max-w-6xl mx-auto">

      {/* ── Header: Store Details ──────────────────────────────── */}
      <div className="p-5 rounded-xl bg-card border border-border space-y-4">
        {/* Top: Store Details Info */}
        <div className="flex items-center gap-4">
          <div className="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-emerald-500 dark:text-emerald-400">
            <StoreIcon className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h2 className="text-xl font-bold text-foreground">
                Store #{storeMeta?.store_id || selectedStoreId}
              </h2>
              {decision && <DecisionBadge decision={decision} size="sm" />}
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              Type {storeMeta?.store_type?.toUpperCase()}
              {storeMeta?.assortment ? ` · Assortment ${storeMeta.assortment.toUpperCase()}` : ''}
              {recommendation && (
                <span className="ml-2 text-muted-foreground">
                  · Last evaluated:{' '}
                  <span className="text-foreground font-medium">
                    {new Date(recommendation.created_at).toLocaleString()}
                  </span>
                </span>
              )}
            </p>
          </div>
        </div>

        {/* ── Single Horizontal Controls Row below Store Details ── */}
        <div className="pt-3 border-t border-border flex flex-wrap items-center gap-2.5">
          {/* Search Store */}
          <div className="relative flex-1 min-w-[120px] max-w-[180px]">
            <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Find store..."
              value={storeSearchQuery}
              onChange={(e) => setStoreSearchQuery(e.target.value)}
              className="w-full pl-8 pr-3 py-2 bg-muted border border-border text-xs text-foreground rounded-lg focus:outline-none focus:border-emerald-500 shadow-sm"
            />
          </div>

          {/* Store Selector */}
          <select
            id="store-details-select"
            value={selectedStoreId}
            onChange={handleStoreChange}
            className="flex-1 min-w-[150px] max-w-[200px] bg-muted border border-border text-xs text-foreground rounded-lg px-3 py-2 focus:outline-none focus:border-emerald-500 shadow-sm"
          >
            {filteredStores.map((s) => (
              <option key={s.store_id} value={s.store_id}>
                Store #{s.store_id} ({s.store_type?.toUpperCase()})
              </option>
            ))}
          </select>

          {/* Simulation Button */}
          <button
            onClick={() => onNavigateToSimulation(selectedStoreId)}
            className="flex-1 min-w-[100px] flex items-center justify-center gap-1.5 px-3 py-2 bg-muted hover:bg-muted/80 text-foreground text-xs font-medium rounded-lg border border-border transition-colors shadow-sm"
          >
            <Cpu className="w-3.5 h-3.5 text-sky-500 dark:text-sky-400" />
            <span>Simulation</span>
          </button>

          
         {/* Inventory Button */}
          <button
            onClick={() => onNavigateToInventory(selectedStoreId)}
            className="flex-1 min-w-[140px] flex items-center justify-center gap-1.5 px-4 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-semibold rounded-lg transition-colors shadow-sm"
          >
            <PlayCircle className="w-3.5 h-3.5" />
            <span>Evaluate</span>
          </button>

          {/* Refresh Button */}
          <button
            onClick={() => fetchStoreData(selectedStoreId)}
            title="Reload without evaluating"
            className="flex-1 min-w-[90px] flex items-center justify-center gap-1.5 px-3 py-2 bg-muted hover:bg-muted/80 text-foreground text-xs font-medium rounded-lg border border-border transition-colors shadow-sm"
          >
            <RefreshCw className="w-3.5 h-3.5 text-muted-foreground" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Alerts */}
      {error && <ErrorAlert message={error} onRetry={() => fetchStoreData(selectedStoreId)} />}
      {evaluationSuccess && (
        <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" />
            <span className="font-medium text-emerald-600 dark:text-emerald-400">Evaluation complete — {evaluationSuccess}</span>
          </div>
          <button onClick={() => setEvaluationSuccess(null)} className="text-muted-foreground hover:text-foreground text-[11px]">Dismiss</button>
        </div>
      )}

      {/* ── Section 1: Status & Overview Cards ───────────────────── */}
      {decision ? (
        <div className={`p-5 rounded-xl border ${
          isReorder
            ? 'bg-rose-500/10 border-rose-500/30'
            : 'bg-emerald-500/10 border-emerald-500/30'
        }`}>
          <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
            <div className="space-y-3 flex-1">
              <div className="flex items-center gap-3 flex-wrap">
                <DecisionBadge decision={decision} size="lg" />
                {isReorder ? (
                  <span className="text-sm font-semibold text-rose-600 dark:text-rose-400">Reorder needed</span>
                ) : (
                  <span className="text-sm font-semibold text-emerald-600 dark:text-emerald-400">Stock level is healthy</span>
                )}
              </div>
              <p className="text-xs text-foreground/80 max-w-lg leading-relaxed">
                {isReorder
                  ? `Current stock has fallen to or below the reorder level. A replenishment order of ${Math.round(orderUnits).toLocaleString()} units is recommended to reach target stock.`
                  : `Stock is safely above the reorder level. No replenishment order is required at this time.`}
              </p>

              {/* 4 Inventory-focused mini-cards */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
                <div className="p-3 bg-background/60 rounded-lg border border-border/60">
                  <p className="text-[11px] text-muted-foreground">Current Stock</p>
                  <p className="text-base font-bold text-sky-600 dark:text-sky-400 mt-0.5">
                    {Math.round(currentStock).toLocaleString()}
                    <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
                  </p>
                </div>
                <div className="p-3 bg-background/60 rounded-lg border border-border/60">
                  <p className="text-[11px] text-muted-foreground">Reorder Level</p>
                  <p className="text-base font-bold text-rose-600 dark:text-rose-400 mt-0.5">
                    {reorderLevel ? Math.round(reorderLevel).toLocaleString() : '—'}
                    <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
                  </p>
                </div>
                <div className="p-3 bg-background/60 rounded-lg border border-border/60">
                  <p className="text-[11px] text-muted-foreground">Target Stock</p>
                  <p className="text-base font-bold text-emerald-600 dark:text-emerald-400 mt-0.5">
                    {targetStock ? Math.round(targetStock).toLocaleString() : '—'}
                    <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
                  </p>
                </div>
                <div className="p-3 bg-background/60 rounded-lg border border-border/60">
                  <p className="text-[11px] text-muted-foreground">Incoming Stock</p>
                  <p className="text-base font-bold text-indigo-600 dark:text-indigo-400 mt-0.5">
                    {Math.round(incomingStock).toLocaleString()}
                    <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
                  </p>
                </div>
              </div>
            </div>

            {/* Prominent order box for REORDER */}
            {isReorder && (
              <div className="p-4 bg-rose-500/15 border border-rose-500/30 rounded-xl text-center shrink-0 min-w-[140px]">
                <p className="text-[10px] uppercase font-bold text-rose-600 dark:text-rose-400 tracking-wider">Recommended Order</p>
                <p className="text-2xl font-bold text-foreground mt-1">
                  +{Math.round(orderUnits).toLocaleString()}
                </p>
                <p className="text-xs text-muted-foreground">units</p>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="p-5 rounded-xl bg-muted/60 border border-border flex items-center justify-between flex-wrap gap-4">
          <div className="flex items-center gap-3">
            <AlertTriangle className="w-5 h-5 text-amber-500 shrink-0" />
            <div>
              <p className="text-sm font-semibold text-foreground">No evaluation yet</p>
              <p className="text-xs text-muted-foreground mt-0.5">
                Go to <strong>Inventory</strong> and click <strong>SAVE &amp; EVALUATE</strong>, or click Evaluate above.
              </p>
            </div>
          </div>
          <button
            onClick={handleEvaluate}
            disabled={evaluating}
            className="flex items-center gap-2 px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold rounded-lg transition-colors shadow-sm shrink-0"
          >
            <PlayCircle className="w-4 h-4" />
            Evaluate
          </button>
        </div>
      )}

      {/* ── Section 2: Inventory Breakdown & Stock Levels Graph ── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">

        {/* Stock Breakdown Card */}
        <div className="p-5 rounded-xl bg-card border border-border space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Layers className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
              <h3 className="text-sm font-semibold text-foreground">Inventory Breakdown</h3>
            </div>
            {decision && <DecisionBadge decision={decision} size="sm" />}
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <div className="p-3 bg-muted/50 rounded-lg border border-border">
              <p className="text-muted-foreground text-[11px]">Current Stock</p>
              <p className="text-lg font-bold text-sky-600 dark:text-sky-400 mt-0.5">
                {Math.round(currentStock).toLocaleString()}
                <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
              </p>
              <p className="text-[10px] text-muted-foreground mt-0.5">On-hand inventory</p>
            </div>

            <div className="p-3 bg-muted/50 rounded-lg border border-border">
              <p className="text-muted-foreground text-[11px]">Incoming Stock</p>
              <p className="text-lg font-bold text-indigo-600 dark:text-indigo-400 mt-0.5">
                {Math.round(incomingStock).toLocaleString()}
                <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
              </p>
              <p className="text-[10px] text-muted-foreground mt-0.5">Units in transit</p>
            </div>

            <div className="p-3 bg-muted/50 rounded-lg border border-border">
              <p className="text-muted-foreground text-[11px]">Reorder Level</p>
              <p className="text-lg font-bold text-rose-600 dark:text-rose-400 mt-0.5">
                {reorderLevel ? Math.round(reorderLevel).toLocaleString() : '—'}
                <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
              </p>
              <p className="text-[10px] text-muted-foreground mt-0.5">Minimum safety trigger</p>
            </div>

            <div className="p-3 bg-muted/50 rounded-lg border border-border">
              <p className="text-muted-foreground text-[11px]">Target Stock</p>
              <p className="text-lg font-bold text-emerald-600 dark:text-emerald-400 mt-0.5">
                {targetStock ? Math.round(targetStock).toLocaleString() : '—'}
                <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
              </p>
              <p className="text-[10px] text-muted-foreground mt-0.5">Full stock capacity</p>
            </div>
          </div>

          <div className="p-3 bg-muted/30 rounded-lg border border-border/80 flex items-center justify-between text-xs">
            <div>
              <span className="text-muted-foreground text-[11px]">Stock Position (Current + Incoming)</span>
              <p className="text-sm font-bold text-foreground mt-0.5">
                {Math.round(currentStock + incomingStock).toLocaleString()} units
              </p>
            </div>
            <div className="text-right">
              <span className="text-muted-foreground text-[11px]">Order Recommended</span>
              <p className={`text-sm font-bold mt-0.5 ${orderUnits > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'}`}>
                {orderUnits > 0 ? `+${Math.round(orderUnits).toLocaleString()} units` : 'None required'}
              </p>
            </div>
          </div>

          <button
            onClick={() => onNavigateToInventory(selectedStoreId)}
            className="w-full flex items-center justify-center gap-1.5 py-2 text-xs font-medium text-muted-foreground hover:text-foreground border border-dashed border-border rounded-lg hover:border-emerald-500/50 transition-colors"
          >
            <Package className="w-3.5 h-3.5" />
            Edit Settings in Inventory
          </button>
        </div>

        {/* Stock Levels & Reorder Status Chart */}
        <div className="p-5 rounded-xl bg-card border border-border space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
              <h3 className="text-sm font-semibold text-foreground">Stock Levels &amp; Parameters</h3>
            </div>
            <span className="text-[11px] text-muted-foreground">Current day evaluation</span>
          </div>

          {stockHistory.length > 0 ? (
            <div className="h-56 w-full chart-enter">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stockHistory} margin={{ top: 15, right: 20, left: -5, bottom: 5 }} barSize={40}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="hsl(var(--border))" opacity={0.6} />
                  <XAxis
                    dataKey="label"
                    stroke="#71717a"
                    tick={{ fontSize: 11 }}
                  />
                  <YAxis stroke="#71717a" tick={{ fontSize: 11 }} />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    formatter={(val, name) => [`${Math.round(val).toLocaleString()} units`, name]}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '8px' }} />
                  <Bar
                    dataKey="Current Stock"
                    fill="#0284c7"
                    radius={[4, 4, 0, 0]}
                    animationDuration={700}
                    animationEasing="ease-out"
                  />
                  <Bar
                    dataKey="Reorder Level"
                    fill="#ef4444"
                    radius={[4, 4, 0, 0]}
                    animationDuration={850}
                    animationEasing="ease-out"
                  />
                  <Bar
                    dataKey="Target Stock"
                    fill="#10b981"
                    radius={[4, 4, 0, 0]}
                    animationDuration={1000}
                    animationEasing="ease-out"
                  />
                  {stockHistory[0]?.['Incoming Stock'] > 0 && (
                    <Bar
                      dataKey="Incoming Stock"
                      fill="#6366f1"
                      radius={[4, 4, 0, 0]}
                      animationDuration={1100}
                      animationEasing="ease-out"
                    />
                  )}
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-56 flex items-center justify-center text-muted-foreground text-xs">
              No inventory data available for this store.
            </div>
          )}
        </div>
      </div>

      {/* ── Section 3: Recent Evaluations ───────────────────────── */}
      {recentHistory.length > 0 && (
        <div className="p-5 rounded-xl bg-card border border-border space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
              <h3 className="text-sm font-semibold text-foreground">Recent Evaluations</h3>
            </div>
            <button
              onClick={onNavigateToHistory}
              className="inline-flex items-center gap-1 text-xs text-emerald-600 dark:text-emerald-400 hover:underline font-medium"
            >
              View History <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-foreground">
              <thead className="bg-muted/50 text-[11px] font-semibold text-muted-foreground uppercase border-b border-border">
                <tr>
                  <th className="py-2.5 px-3">Date</th>
                  <th className="py-2.5 px-3 text-right">Stock Position</th>
                  <th className="py-2.5 px-3 text-right">Reorder Level</th>
                  <th className="py-2.5 px-3 text-right">Target Stock</th>
                  <th className="py-2.5 px-3 text-right">Order Units</th>
                  <th className="py-2.5 px-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {recentHistory.map((h) => (
                  <tr key={h.id} className="hover:bg-muted/40 transition-colors">
                    <td className="py-2 px-3 text-muted-foreground">{new Date(h.created_at).toLocaleString()}</td>
                    <td className="py-2 px-3 text-right font-mono text-sky-600 dark:text-sky-400">{Math.round(h.inventory_position).toLocaleString()}</td>
                    <td className="py-2 px-3 text-right font-mono text-rose-600 dark:text-rose-400">{Math.round(h.reorder_point).toLocaleString()}</td>
                    <td className="py-2 px-3 text-right font-mono text-emerald-600 dark:text-emerald-400">{Math.round(h.target_stock).toLocaleString()}</td>
                    <td className="py-2 px-3 text-right font-mono font-bold text-amber-600 dark:text-amber-400">
                      {h.recommended_order_qty > 0 ? `+${Math.round(h.recommended_order_qty).toLocaleString()}` : '—'}
                    </td>
                    <td className="py-2 px-3">
                      <DecisionBadge decision={h.decision} size="sm" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── Section 4: How It Works (collapsed) ────────────────── */}
      <div className="p-5 rounded-xl bg-card border border-border">
        <button
          onClick={() => setShowHowItWorks((p) => !p)}
          className="w-full flex items-center justify-between text-left"
        >
          <div className="flex items-center gap-2">
            <HelpCircle className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
            <h3 className="text-sm font-semibold text-foreground">How Inventory Calculations Work</h3>
          </div>
          <span className="text-xs text-emerald-600 dark:text-emerald-400">
            {showHowItWorks ? 'Hide' : 'Show details'}
          </span>
        </button>

        {showHowItWorks && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 text-xs pt-4 mt-2 border-t border-border">
            <div className="p-3.5 rounded-lg bg-muted/50 border border-border space-y-1">
              <span className="font-semibold text-sky-600 dark:text-sky-400 block">1. Current Stock</span>
              <p className="text-[11px] text-muted-foreground">On-hand inventory currently available in the store.</p>
            </div>
            <div className="p-3.5 rounded-lg bg-muted/50 border border-border space-y-1">
              <span className="font-semibold text-indigo-600 dark:text-indigo-400 block">2. Incoming Stock</span>
              <p className="text-[11px] text-muted-foreground">Units on order currently in transit from suppliers.</p>
            </div>
            <div className="p-3.5 rounded-lg bg-muted/50 border border-border space-y-1">
              <span className="font-semibold text-rose-600 dark:text-rose-400 block">3. Reorder Level</span>
              <p className="text-[11px] text-muted-foreground">Safety threshold. If stock falls to or below this level, reorder is triggered.</p>
            </div>
            <div className="p-3.5 rounded-lg bg-muted/50 border border-border space-y-1">
              <span className="font-semibold text-emerald-600 dark:text-emerald-400 block">4. Target Stock</span>
              <p className="text-[11px] text-muted-foreground">Desired inventory level covering lead time and safety buffer.</p>
            </div>
            <div className="p-3.5 rounded-lg bg-muted/50 border border-border space-y-1 md:col-span-2 lg:col-span-2">
              <span className="font-semibold text-amber-600 dark:text-amber-400 block">5. Recommended Order</span>
              <p className="text-[11px] text-muted-foreground">Units required to restore inventory position back up to Target Stock.</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
