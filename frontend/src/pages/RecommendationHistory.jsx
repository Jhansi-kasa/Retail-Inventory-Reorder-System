import React, { useState, useEffect } from 'react';
import {
  History as HistoryIcon,
  Store as StoreIcon,
  Filter,
  RefreshCw,
  ArrowRight,
  TrendingUp,
  Package,
  Calendar,
} from 'lucide-react';
import api from '../services/api';
import DecisionBadge from '../components/DecisionBadge';
import LoadingSpinner from '../components/LoadingSpinner';
import ErrorAlert from '../components/ErrorAlert';
import StatCard from '../components/StatCard';

export default function RecommendationHistory({ onSelectStore, onViewStoreDetails, stores = [] }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [recommendations, setRecommendations] = useState([]);
  const [totalCount, setTotalCount] = useState(0);

  // Filters
  const [selectedStoreFilter, setSelectedStoreFilter] = useState('');
  const [selectedDecisionFilter, setSelectedDecisionFilter] = useState('');

  const fetchHistory = async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.getAllRecommendations({
        limit: 100,
        store_id: selectedStoreFilter ? Number(selectedStoreFilter) : undefined,
        decision: selectedDecisionFilter || undefined,
      });
      setRecommendations(res.recommendations || []);
      setTotalCount(res.total || 0);
    } catch (err) {
      console.error('Failed to load recommendations history:', err);
      setError(err.response?.data?.detail || 'Failed to load recommendation history.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHistory();
  }, [selectedStoreFilter, selectedDecisionFilter]);

  const reorderCount = recommendations.filter((r) => r.decision === 'REORDER').length;
  const noReorderCount = recommendations.filter((r) => r.decision === 'NO_REORDER').length;

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-card p-6 rounded-xl border border-border">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-bold text-foreground flex items-center gap-2">
              <HistoryIcon className="w-5 h-5 text-emerald-500 dark:text-emerald-400" />
              History
            </h2>
            <span className="text-xs font-medium px-2.5 py-0.5 rounded-full bg-muted text-muted-foreground border border-border">
              Audit Trail
            </span>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Historical log of all inventory replenishment calculations executed across stores.
          </p>
        </div>

        <button
          onClick={fetchHistory}
          className="self-start sm:self-auto flex items-center gap-2 px-3 py-2 text-xs font-medium text-foreground bg-muted hover:bg-muted/80 rounded-lg border border-border transition-colors"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh</span>
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard
          title="Total Records"
          value={totalCount.toString()}
          subtext="Saved calculations"
          icon={HistoryIcon}
          color="sky"
        />
        <StatCard
          title="Need Reorder"
          value={reorderCount.toString()}
          subtext={`${totalCount > 0 ? Math.round((reorderCount / totalCount) * 100) : 0}% of runs`}
          icon={TrendingUp}
          color="rose"
        />
        <StatCard
          title="Stock OK"
          value={noReorderCount.toString()}
          subtext={`${totalCount > 0 ? Math.round((noReorderCount / totalCount) * 100) : 0}% of runs`}
          icon={Package}
          color="emerald"
        />
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center gap-3 bg-card p-4 rounded-xl border border-border">
        <div className="flex items-center gap-2 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
          <Filter className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
          Filter:
        </div>

        {/* Store Filter */}
        <select
          value={selectedStoreFilter}
          onChange={(e) => setSelectedStoreFilter(e.target.value)}
          className="px-3 py-1.5 bg-muted border border-border rounded-lg text-xs text-foreground focus:outline-none focus:border-emerald-500"
        >
          <option value="">All Stores</option>
          {stores.map((s) => (
            <option key={s.store_id} value={s.store_id}>
              Store #{s.store_id} (Type {s.store_type?.toUpperCase()})
            </option>
          ))}
        </select>

        {/* Decision Filter */}
        <select
          value={selectedDecisionFilter}
          onChange={(e) => setSelectedDecisionFilter(e.target.value)}
          className="px-3 py-1.5 bg-muted border border-border rounded-lg text-xs text-foreground focus:outline-none focus:border-emerald-500"
        >
          <option value="">All Decisions</option>
          <option value="REORDER">Need Reorder</option>
          <option value="NO_REORDER">Stock OK</option>
        </select>

        {(selectedStoreFilter || selectedDecisionFilter) && (
          <button
            onClick={() => {
              setSelectedStoreFilter('');
              setSelectedDecisionFilter('');
            }}
            className="text-xs text-muted-foreground hover:text-foreground underline ml-auto"
          >
            Clear Filters
          </button>
        )}
      </div>

      {/* Content Area */}
      {loading ? (
        <LoadingSpinner message="Fetching recommendation history..." />
      ) : error ? (
        <ErrorAlert message={error} onRetry={fetchHistory} />
      ) : recommendations.length === 0 ? (
        <div className="p-12 text-center rounded-xl bg-card border border-border space-y-3">
          <HistoryIcon className="w-8 h-8 text-muted-foreground mx-auto" />
          <h3 className="text-sm font-semibold text-foreground">No Records Found</h3>
          <p className="text-xs text-muted-foreground max-w-sm mx-auto">
            {selectedStoreFilter || selectedDecisionFilter
              ? 'No recommendations match the current filter criteria.'
              : 'Run a reorder recommendation from the Store page to populate history.'}
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-border bg-card">
          <table className="w-full text-left text-xs text-foreground">
            <thead className="bg-muted/50 text-[11px] font-semibold text-muted-foreground uppercase tracking-wider border-b border-border">
              <tr>
                <th className="py-3 px-4">Run #</th>
                <th className="py-3 px-4">Store</th>
                <th className="py-3 px-4">Date</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">Daily Demand</th>
                <th className="py-3 px-4 text-right">Safety Stock</th>
                <th className="py-3 px-4 text-right">Reorder Level</th>
                <th className="py-3 px-4 text-right">Order Units</th>
                <th className="py-3 px-4 text-center">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {recommendations.map((rec) => (
                <tr key={rec.id} className="hover:bg-muted/40 transition-colors">
                  <td className="py-3 px-4 font-mono text-muted-foreground">#{rec.id}</td>
                  <td className="py-3 px-4 font-semibold text-foreground">
                    <div className="flex items-center gap-1.5">
                      <StoreIcon className="w-3.5 h-3.5 text-emerald-500 dark:text-emerald-400" />
                      <span>Store #{rec.store_id}</span>
                    </div>
                  </td>
                  <td className="py-3 px-4 text-muted-foreground">
                    <div className="flex items-center gap-1.5">
                      <Calendar className="w-3 h-3 text-muted-foreground" />
                      <span>{new Date(rec.created_at).toLocaleString()}</span>
                    </div>
                  </td>
                  <td className="py-3 px-4">
                    <DecisionBadge decision={rec.decision} size="sm" />
                  </td>
                  <td className="py-3 px-4 text-right font-mono">
                    {Math.round(rec.forecast_daily_demand).toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-sky-600 dark:text-sky-400">
                    {Math.round(rec.safety_stock).toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-amber-600 dark:text-amber-400">
                    {Math.round(rec.reorder_point).toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-right font-mono font-bold text-emerald-600 dark:text-emerald-400">
                    {Math.round(rec.recommended_order_qty).toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-center">
                    <button
                      onClick={() => {
                        if (onSelectStore) onSelectStore(rec.store_id);
                        if (onViewStoreDetails) onViewStoreDetails(rec.store_id);
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-muted hover:bg-muted/80 text-foreground text-[11px] font-medium transition-colors border border-border"
                    >
                      <span>Inspect</span>
                      <ArrowRight className="w-3 h-3 text-emerald-500 dark:text-emerald-400" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
