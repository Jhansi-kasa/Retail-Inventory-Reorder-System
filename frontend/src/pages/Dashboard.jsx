import React, { useState, useEffect } from 'react';
import {
  Store as StoreIcon,
  AlertTriangle,
  Package,
  TrendingUp,
  ArrowRight,
  Search,
  PieChart as PieIcon,
  BarChart3,
  Sparkles,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  PieChart,
  Pie,
  Cell,
} from 'recharts';
import api from '../services/api';
import StatCard from '../components/StatCard';
import DecisionBadge from '../components/DecisionBadge';
import LoadingSpinner from '../components/LoadingSpinner';
import ErrorAlert from '../components/ErrorAlert';

const STATUS_COLORS = {
  REORDER: '#f43f5e',
  NO_REORDER: '#10b981',
};

// Central place to keep entrance-animation timing consistent across every
// chart/card on this page instead of scattering magic numbers everywhere.
const ANIM = {
  kpiStagger: 90, // ms between each KPI card
  rowStagger: 35, // ms between each table row
  chart: { duration: 900, easing: 'ease-out' },
};

export default function Dashboard({ onSelectStore }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [networkSummary, setNetworkSummary] = useState(null);
  const [stores, setStores] = useState([]);
  const [totalStores, setTotalStores] = useState(0);
  const [storeSummaries, setStoreSummaries] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [storeTypeFilter, setStoreTypeFilter] = useState('');
  const [assortmentFilter, setAssortmentFilter] = useState('');
  const [refreshing, setRefreshing] = useState(false);

  // Simulation State
  const [simulationStatus, setSimulationStatus] = useState(null);
  const [simulationMessage, setSimulationMessage] = useState(null); // was referenced but never declared

  const fetchSimulationStatus = async () => {
    try {
      const statusData = await api.getSimulationStatus();
      setSimulationStatus(statusData);
    } catch (err) {
      console.warn('Could not fetch simulation status:', err);
    }
  };

  const fetchDashboardData = async () => {
    try {
      setError(null);
      setLoading(true);

      // 1. Fetch lightweight network-level KPI summary across ALL 1,115 evaluated stores
      const summaryData = await api.getNetworkSummary({
        store_type: storeTypeFilter || undefined,
        assortment: assortmentFilter || undefined,
      });
      setNetworkSummary(summaryData);

      // 2. Fetch paginated stores list for the table
      const storeData = await api.getStores({
        skip: 0,
        limit: 50,
        store_type: storeTypeFilter || undefined,
        assortment: assortmentFilter || undefined,
      });
      setStores(storeData.stores || []);
      setTotalStores(storeData.total || 0);

      // 3. Fetch latest saved recommendations for displayed stores
      const displayedStores = (storeData.stores || []).slice(0, 50);
      const summaryPromises = displayedStores.map(async (store) => {
        try {
          const rec = await api.getLatestStoreRecommendation(store.store_id);
          return {
            ...store,
            recommendation: rec,
          };
        } catch (err) {
          return {
            ...store,
            recommendation: null,
          };
        }
      });

      const summaries = await Promise.all(summaryPromises);
      setStoreSummaries(summaries);

      // 4. Fetch simulation status
      await fetchSimulationStatus();
    } catch (err) {
      console.error('Failed to load dashboard data:', err);
      setError(err.response?.data?.detail || err.message || 'Error loading dashboard');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchDashboardData();
  }, [storeTypeFilter, assortmentFilter]);

  const handleRefresh = () => {
    setRefreshing(true);
    fetchDashboardData();
  };

  // Aggregated KPIs from whole network summary
  const totalStoresCount = networkSummary?.total_stores_in_db || totalStores || 1115;
  const evaluatedStoresCount = networkSummary?.evaluated_stores || 0;
  const reorderCount = networkSummary?.reorder_count || 0;
  const healthyCount = networkSummary?.healthy_count || 0;
  const totalRecommendedQty = networkSummary?.total_order_units || 0;
  const avgForecast = networkSummary?.avg_daily_demand || 0;

  // Chart data: sample stores from summary
  const chartPositionData = (networkSummary?.sample_chart_stores || []).map((s) => ({
    name: `Store #${s.store_id}`,
    position: s.inventory_position,
    rop: s.reorder_point,
    target: s.target_stock,
  }));

  // Chart data: Status distribution
  const statusPieData = [
    { name: 'Need Reorder', value: reorderCount, color: STATUS_COLORS.REORDER },
    { name: 'Stock OK', value: healthyCount, color: STATUS_COLORS.NO_REORDER },
  ].filter((d) => d.value > 0);

  // Filtered stores locally for quick search in the table
  const filteredStores = storeSummaries.filter((s) => {
    if (!searchQuery) return true;
    const q = searchQuery.trim().toLowerCase();
    return (
      s.store_id.toString().includes(q) ||
      s.store_type.toLowerCase().includes(q) ||
      s.assortment.toLowerCase().includes(q)
    );
  });

  if (loading && !refreshing && !networkSummary) {
    return <LoadingSpinner message="Loading dashboard data..." />;
  }

  const kpiCards = [
    {
      title: 'Stores',
      value: totalStoresCount.toLocaleString(),
      subtext: 'Total network stores',
      icon: StoreIcon,
      color: 'emerald',
    },
    {
      title: 'Need Reorder',
      value: reorderCount,
      subtext: `Evaluated: ${evaluatedStoresCount} / ${totalStoresCount}`,
      icon: AlertTriangle,
      color: reorderCount > 0 ? 'rose' : 'emerald',
      trend: reorderCount > 0 ? 'Action Needed' : 'Optimal',
    },
    {
      title: 'Order Units',
      value: `${Math.round(totalRecommendedQty).toLocaleString()} units`,
      subtext: 'Total units to reorder',
      icon: Package,
      color: 'amber',
    },
    {
      title: 'Daily Demand',
      value: `${Math.round(avgForecast).toLocaleString()} units/day`,
      subtext: 'Average daily demand',
      icon: TrendingUp,
      color: 'sky',
    },
  ];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Entrance-animation keyframes shared by every chart/card on this page.
          Defined once here so `chart-enter`, `kpi-enter`, and `row-enter`
          actually do something instead of being no-op class names. */}
      <style>{`
        @keyframes chartEnter {
          from { opacity: 0; transform: translateY(10px) scale(0.98); }
          to { opacity: 1; transform: translateY(0) scale(1); }
        }
        @keyframes cardEnter {
          from { opacity: 0; transform: translateY(14px); }
          to { opacity: 1; transform: translateY(0); }
        }
        @keyframes rowEnter {
          from { opacity: 0; transform: translateX(-6px); }
          to { opacity: 1; transform: translateX(0); }
        }
        .chart-enter {
          animation: chartEnter ${ANIM.chart.duration}ms ${ANIM.chart.easing} both;
        }
        .kpi-enter {
          animation: cardEnter 500ms ease-out both;
        }
        .row-enter {
          animation: rowEnter 400ms ease-out both;
        }
        @media (prefers-reduced-motion: reduce) {
          .chart-enter, .kpi-enter, .row-enter {
            animation: none !important;
          }
        }
      `}</style>

      {/* Top Header with Filters */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-foreground flex items-center gap-2.5">
            <BarChart3 className="w-5 h-5 text-emerald-500 dark:text-emerald-400" />
            Dashboard
          </h2>
          <p className="text-xs text-muted-foreground mt-1">
            Store inventory monitoring and automated reorder calculations across all {totalStoresCount.toLocaleString()} stores.
          </p>
        </div>

        {/* Header Controls: Filters + Actions */}
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2">
            <select
              value={storeTypeFilter}
              onChange={(e) => setStoreTypeFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg bg-card border border-border text-xs text-foreground focus:outline-none focus:border-emerald-500 shadow-sm"
              title="Filter network summary and stores by Store Type"
            >
              <option value="">All Store Types</option>
              <option value="a">Type A</option>
              <option value="b">Type B</option>
              <option value="c">Type C</option>
              <option value="d">Type D</option>
            </select>

            <select
              value={assortmentFilter}
              onChange={(e) => setAssortmentFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg bg-card border border-border text-xs text-foreground focus:outline-none focus:border-emerald-500 shadow-sm"
              title="Filter network summary and stores by Assortment"
            >
              <option value="">All Assortments</option>
              <option value="a">Assortment A</option>
              <option value="b">Assortment B</option>
              <option value="c">Assortment C</option>
            </select>
          </div>
        </div>
      </div>

      {/* Inventory Simulation Summary Card */}
      <div className="p-5 rounded-xl bg-card border border-border space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border pb-3">
          <div className="flex items-center gap-2.5">
            <div className="p-2 bg-emerald-500/10 border border-emerald-500/20 rounded-lg text-emerald-500 dark:text-emerald-400">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-foreground flex items-center gap-2">
                Inventory Simulation
                {simulationStatus?.initialized_stores_count > 0 && (
                  <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
                    Day {simulationStatus.current_simulated_day}
                  </span>
                )}
              </h3>
              <p className="text-xs text-muted-foreground mt-0.5">
                Simulated day-by-day customer demand, stock depletion, and supplier order delivery across the network.
              </p>
            </div>
          </div>
        </div>

        {simulationMessage && (
          <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 dark:text-emerald-300 text-xs flex items-center justify-between kpi-enter">
            <span className="font-medium">{simulationMessage}</span>
            <button onClick={() => setSimulationMessage(null)} className="text-[11px] opacity-75 hover:opacity-100">
              Dismiss
            </button>
          </div>
        )}

        {/* Simulation Summary Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <div className="p-3 bg-muted/50 rounded-lg border border-border">
            <span className="text-muted-foreground block text-[11px]">Stores</span>
            <span className="text-base font-bold text-foreground mt-0.5 block">
              {simulationStatus ? simulationStatus.initialized_stores_count : 0}
              <span className="text-[11px] font-normal text-muted-foreground"> / {totalStores || 1115}</span>
            </span>
          </div>

          <div className="p-3 bg-muted/50 rounded-lg border border-border">
            <span className="text-muted-foreground block text-[11px]">Day</span>
            <span className="text-base font-bold text-sky-600 dark:text-sky-400 mt-0.5 block">
              Day {simulationStatus ? simulationStatus.current_simulated_day : 1}
            </span>
          </div>

          <div className="p-3 bg-muted/50 rounded-lg border border-border">
            <span className="text-muted-foreground block text-[11px]">Low Stock</span>
            <span className="text-base font-bold text-rose-600 dark:text-rose-400 mt-0.5 block">
              {simulationStatus ? simulationStatus.stores_needing_reorder_count : 0}
              <span className="text-[11px] font-normal text-muted-foreground"> stores</span>
            </span>
          </div>

          <div className="p-3 bg-muted/50 rounded-lg border border-border">
            <span className="text-muted-foreground block text-[11px]">Orders</span>
            <span className="text-base font-bold text-indigo-600 dark:text-indigo-400 mt-0.5 block">
              {simulationStatus ? simulationStatus.total_pending_orders_count : 0}
              <span className="text-[11px] font-normal text-muted-foreground"> pending</span>
            </span>
          </div>

          <div className="p-3 bg-muted/50 rounded-lg border border-border col-span-2 sm:col-span-1">
            <span className="text-muted-foreground block text-[11px]">Units Ordered</span>
            <span className="text-base font-bold text-emerald-600 dark:text-emerald-400 mt-0.5 block">
              {simulationStatus ? Math.round(simulationStatus.total_units_ordered).toLocaleString() : 0}
              <span className="text-[11px] font-normal text-muted-foreground"> units</span>
            </span>
          </div>
        </div>
      </div>

      {error && <ErrorAlert message={error} onRetry={fetchDashboardData} />}
{/* KPI Cards — equal height with staggered entrance */}
<div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 items-stretch">
  {kpiCards.map((card, i) => (
    <div
      key={card.title}
      className="kpi-enter h-full"
      style={{
        animationDelay: `${i * ANIM.kpiStagger}ms`,
      }}
    >
      <StatCard
        title={card.title}
        value={card.value}
        subtext={card.subtext}
        icon={card.icon}
        color={card.color}
        trend={card.trend}
      />
    </div>
  ))}
</div>
      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Stock vs Reorder Bar Chart */}
        <div className="lg:col-span-2 p-5 rounded-xl bg-card border border-border">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-foreground">
                Stock vs Reorder Levels
              </h3>
              <p className="text-xs text-muted-foreground mt-0.5">
                Reorder is triggered whenever Stock ≤ Reorder Level
              </p>
            </div>
            <span className="text-[11px] px-2 py-0.5 rounded bg-muted text-muted-foreground border border-border">
              Sample Stores
            </span>
          </div>

          <div className="h-64 w-full chart-enter">
            {chartPositionData.length > 0 ? (
              // `key` is derived from the actual data, not just a static string.
              // Recharts only plays its draw-in animation on genuine (re)mounts —
              // reusing the same component instance across refreshes/filter
              // changes is exactly why the animation looked like it "wasn't working".
              <ResponsiveContainer key={JSON.stringify(chartPositionData)} width="100%" height="100%">
                <BarChart data={chartPositionData} margin={{ top: 10, right: 20, left: -15, bottom: 0 }} barGap={4} barCategoryGap="20%">
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="hsl(var(--border))" opacity={0.6} />
                  <XAxis dataKey="name" stroke="#71717a" fontSize={11} />
                  <YAxis stroke="#71717a" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'hsl(var(--card))',
                      borderColor: 'hsl(var(--border))',
                      color: 'hsl(var(--card-foreground))',
                      borderRadius: '8px',
                      fontSize: '12px',
                    }}
                    cursor={{ fill: 'hsl(var(--muted))', opacity: 0.3 }}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '8px' }} />
                  <Bar
                    dataKey="position"
                    name="Current Stock"
                    fill="#0ea5e9"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive
                    animationBegin={0}
                    animationDuration={900}
                    animationEasing="ease-out"
                  />
                  <Bar
                    dataKey="rop"
                    name="Reorder Level"
                    fill="#f43f5e"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive
                    animationBegin={150}
                    animationDuration={900}
                    animationEasing="ease-out"
                  />
                  <Bar
                    dataKey="target"
                    name="Target Stock"
                    fill="#10b981"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive
                    animationBegin={300}
                    animationDuration={900}
                    animationEasing="ease-out"
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-muted-foreground">
                No evaluated stores yet.
              </div>
            )}
          </div>
        </div>

        {/* Status Distribution Donut Chart */}
        <div className="p-5 rounded-xl bg-card border border-border flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-semibold text-foreground">Status</h3>
              <PieIcon className="w-4 h-4 text-muted-foreground" />
            </div>
            <p className="text-xs text-muted-foreground">Evaluated stores reorder ratio ({evaluatedStoresCount} stores)</p>
          </div>

          <div className="h-48 w-full my-auto chart-enter" style={{ animationDelay: '120ms' }}>
            {statusPieData.length > 0 ? (
              <ResponsiveContainer key={JSON.stringify(statusPieData)} width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={statusPieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={45}
                    outerRadius={70}
                    paddingAngle={5}
                    isAnimationActive
                    animationBegin={80}
                    animationDuration={900}
                    animationEasing="ease-out"
                  >
                    {statusPieData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'hsl(var(--card))',
                      borderColor: 'hsl(var(--border))',
                      color: 'hsl(var(--card-foreground))',
                      borderRadius: '8px',
                      fontSize: '12px',
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-muted-foreground">
                No evaluated store recommendations yet
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-2 pt-3 border-t border-border text-xs">
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-rose-500"></span>
              <span className="text-muted-foreground">Reorder: {reorderCount}</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500"></span>
              <span className="text-muted-foreground">Stock OK: {healthyCount}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Stores Overview Table & Search */}
      <div className="rounded-xl bg-card border border-border overflow-hidden">
        <div className="p-4 border-b border-border flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-foreground">Stores Table</h3>
            <p className="text-xs text-muted-foreground mt-0.5">
              Showing stores matching active header filters. Select any store to inspect details.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <div className="relative w-full sm:w-64">
              <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-2.5" />
              <input
                type="text"
                placeholder="Search by store ID or type..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-muted border border-border text-xs text-foreground placeholder-muted-foreground focus:outline-none focus:border-emerald-500 transition-colors"
              />
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-muted/50 text-muted-foreground uppercase tracking-wider text-[10px] border-b border-border">
              <tr>
                <th className="px-4 py-3 font-semibold">Store</th>
                <th className="px-4 py-3 font-semibold">Type</th>
                <th className="px-4 py-3 font-semibold">Demand</th>
                <th className="px-4 py-3 font-semibold">Stock</th>
                <th className="px-4 py-3 font-semibold">Reorder Level</th>
                <th className="px-4 py-3 font-semibold">Order Units</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {filteredStores.length > 0 ? (
                filteredStores.map((store, i) => {
                  const rec = store.recommendation;
                  return (
                    <tr
                      key={store.store_id}
                      className="hover:bg-muted/40 transition-colors row-enter"
                      style={{ animationDelay: `${Math.min(i, 20) * ANIM.rowStagger}ms` }}
                    >
                      <td className="px-4 py-3 font-semibold text-foreground">
                        Store #{store.store_id}
                      </td>
                      <td className="px-4 py-3 text-muted-foreground">
                        Type {store.store_type.toUpperCase()}
                      </td>
                      <td className="px-4 py-3 text-foreground">
                        {rec ? `${Math.round(rec.forecast_daily_demand).toLocaleString()} units/day` : '—'}
                      </td>
                      <td className="px-4 py-3 text-foreground">
                        {rec ? `${Math.round(rec.inventory_position).toLocaleString()} units` : '—'}
                      </td>
                      <td className="px-4 py-3 text-foreground">
                        {rec ? `${Math.round(rec.reorder_point).toLocaleString()} units` : '—'}
                      </td>
                      <td className="px-4 py-3 font-medium text-amber-500 dark:text-amber-400">
                        {rec && rec.recommended_order_qty > 0
                          ? `${Math.round(rec.recommended_order_qty).toLocaleString()} units`
                          : '0 units'}
                      </td>
                      <td className="px-4 py-3">
                        {rec ? (
                          <DecisionBadge decision={rec.decision} size="sm" />
                        ) : (
                          <span className="text-[11px] px-2 py-0.5 rounded-full bg-muted text-muted-foreground border border-border font-medium">
                            NOT SET
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          onClick={() => onSelectStore(store.store_id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-muted hover:bg-emerald-500/10 hover:text-emerald-600 dark:hover:text-emerald-400 text-foreground text-[11px] font-medium transition-colors border border-border hover:border-emerald-500/30"
                        >
                          <span>Analyze</span>
                          <ArrowRight className="w-3 h-3" />
                        </button>
                      </td>
                    </tr>
                  );
                })
              ) : (
                <tr>
                  <td colSpan="8" className="px-4 py-8 text-center text-xs text-muted-foreground">
                    No stores found matching search/filter criteria.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}