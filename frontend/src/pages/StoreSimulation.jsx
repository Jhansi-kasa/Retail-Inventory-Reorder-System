import React, { useState, useEffect, useMemo } from 'react';
import {
  Store as StoreIcon,
  Package,
  TrendingUp,
  Cpu,
  RefreshCw,
  PlayCircle,
  FastForward,
  RotateCcw,
  CheckCircle2,
  AlertTriangle,
  Search,
  ArrowRight,
  Truck,
  Layers,
  Clock,
  Calendar,
  X,
} from 'lucide-react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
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

// Safe numerical formatting helper - ALWAYS returns clean whole integers, NEVER NaN, undefined, or blank
const formatInteger = (val, fallback = 0) => {
  const num = Number(val);
  if (isNaN(num) || val === null || val === undefined) {
    return Math.round(Number(fallback)).toLocaleString();
  }
  return Math.round(num).toLocaleString();
};

export default function StoreSimulation({
  selectedStoreId,
  onSelectStore,
  onNavigateToStore,
  stores = [],
}) {
  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);

  const [storeMeta, setStoreMeta] = useState(null);
  const [simulationState, setSimulationState] = useState(null);
  const [inventoryHistory, setInventoryHistory] = useState([]);
  const [futureForecast, setFutureForecast] = useState([]);
  const [storeSearchQuery, setStoreSearchQuery] = useState('');

  // Run Day modal state
  const [isRunDayModalOpen, setIsRunDayModalOpen] = useState(false);
  const [enteredSales, setEnteredSales] = useState('');

  const fetchStoreSimulationData = async (storeId) => {
    try {
      setLoading(true);
      setError(null);

      const [meta] = await Promise.all([api.getStore(storeId)]);
      setStoreMeta(meta);

      let currentSimDay = 1;
      try {
        const sim = await api.getStoreSimulation(storeId);
        setSimulationState(sim);
        if (sim && sim.simulated_day) currentSimDay = sim.simulated_day;
      } catch (simErr) {
        setSimulationState(null);
      }

      try {
        const historyData = await api.getStoreInventoryHistory(storeId, 100);
        setInventoryHistory(historyData.history || []);
      } catch (histErr) {
        setInventoryHistory([]);
      }

      // Fetch dynamic 7-day multi-day forecast from XGBoost
      try {
        const forecastRes = await api.getStore7DayForecast(storeId, 1);
        setFutureForecast(forecastRes.forecast || []);
      } catch (fcErr) {
        setFutureForecast([]);
      }
    } catch (err) {
      console.error('Error fetching store simulation data:', err);
      setError(err.response?.data?.detail || err.message || 'Error loading store simulation');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedStoreId) {
      fetchStoreSimulationData(selectedStoreId);
    }
  }, [selectedStoreId]);

  const handleStartSimulation = async () => {
    try {
      setSimulating(true);
      setError(null);
      setMessage(null);
      await api.initializeSimulation({ store_id: selectedStoreId, coverage_days: 5.0 });
      await fetchStoreSimulationData(selectedStoreId);
      setMessage(`Simulation initialized for Store #${selectedStoreId}.`);
    } catch (err) {
      console.error('Failed to initialize simulation:', err);
      setError(err.response?.data?.detail || err.message || 'Failed to initialize simulation');
    } finally {
      setSimulating(false);
    }
  };

  // Open modal pre-filled with XGBoost forecast for the next simulated day
  const handleOpenRunDayModal = () => {
    // Use the Day 1 forecast from the dynamic XGBoost 7-day prediction if available
    // futureForecast is indexed from day 1; find the entry for the upcoming day
    const nextDay = (simulationState?.simulated_day ?? 0) + 1;
    const forecastEntry = futureForecast.find((f) => f.day === nextDay) || futureForecast[0];
    const predicted = forecastEntry
      ? forecastEntry.predicted_sales
      : simulationState
      ? Math.round(simulationState.daily_demand || 0)
      : 0;
    setEnteredSales(predicted.toString());
    setIsRunDayModalOpen(true);
  };

  const handleConfirmRunDay = async (e) => {
    if (e) e.preventDefault();
    try {
      setSimulating(true);
      setError(null);
      setMessage(null);
      setIsRunDayModalOpen(false);

      const salesVal = parseFloat(enteredSales);
      const payload = {
        store_id: selectedStoreId,
        days: 1,
      };

      if (!isNaN(salesVal) && salesVal >= 0) {
        payload.today_sales = salesVal;
      }

      await api.advanceSimulation(payload);
      await fetchStoreSimulationData(selectedStoreId);
      const nextDay = (simulationState?.simulated_day || 1) + 1;
      setMessage(`Advanced to Day ${nextDay}. Inventory, daily sales, and deliveries processed.`);
    } catch (err) {
      console.error('Failed to advance simulation:', err);
      setError(err.response?.data?.detail || err.message || 'Failed to run simulation step');
    } finally {
      setSimulating(false);
    }
  };

  const handleReset = async () => {
    try {
      setSimulating(true);
      setError(null);
      setMessage(null);
      await api.resetSimulation({ store_id: selectedStoreId });
      await fetchStoreSimulationData(selectedStoreId);
      setMessage(`Simulation reset to starting inventory.`);
    } catch (err) {
      console.error('Failed to reset simulation:', err);
      setError(err.response?.data?.detail || err.message || 'Failed to reset simulation');
    } finally {
      setSimulating(false);
    }
  };

  const handleStoreChange = (e) => {
    if (onSelectStore) {
      onSelectStore(parseInt(e.target.value, 10));
    }
  };

  const filteredStores = stores.filter((s) => {
    if (!storeSearchQuery) return true;
    const q = storeSearchQuery.toLowerCase();
    return s.store_id.toString().includes(q) || s.store_type?.toLowerCase().includes(q);
  });

  // Extract clean numbers safely
  const currentStock = simulationState?.current_stock ?? 0;
  const incomingStock = simulationState?.incoming_stock ?? 0;
  const stockPosition = currentStock + incomingStock;
  const reorderLevel = simulationState?.reorder_point ?? 0;
  const targetStock = simulationState?.target_stock ?? 0;
  const dailyDemand = simulationState?.daily_demand ?? 0;
  const decision = simulationState?.decision ?? 'NO_REORDER';
  const simulatedDay = simulationState?.simulated_day ?? 1;
  const isReorder = decision === 'REORDER';

  // Process and sanitize pending orders list
  const pendingOrders = useMemo(() => {
    if (!simulationState || !Array.isArray(simulationState.pending_orders)) return [];
    return simulationState.pending_orders
      .filter((po) => po && po.status === 'PENDING')
      .map((po) => {
        const qty = po.order_quantity || po.quantity || 0;
        const ordDay = po.order_day ?? po.ordered_day ?? 1;
        const arrDay = po.expected_delivery_day ?? po.delivery_day ?? (ordDay + 7);
        const deliveryTime = po.lead_time_days ?? Math.max(1, arrDay - ordDay);
        return {
          id: po.id || `${ordDay}-${arrDay}`,
          quantity: qty,
          orderDay: ordDay,
          arrivalDay: arrDay,
          deliveryTime: deliveryTime,
          status: po.status || 'PENDING',
        };
      });
  }, [simulationState]);

  // 7-day Daily Sales chart data: Shows dynamic XGBoost predictions and evaluated actuals across 7 days
  const dailySalesChartData = useMemo(() => {
    // Map recorded history by simulated_day
    const historyMap = new Map();
    if (inventoryHistory && inventoryHistory.length > 0) {
      inventoryHistory.forEach((item) => {
        const day = item.simulated_day || 1;
        const predictedVal = item.predicted_sales !== undefined && item.predicted_sales !== null
          ? item.predicted_sales
          : item.daily_demand ?? 0;

        let actualVal = null;
        if (item.is_user_actual && item.actual_sales !== undefined && item.actual_sales !== null) {
          actualVal = Math.round(Number(item.actual_sales));
        }

        historyMap.set(day, {
          predicted_sales: Math.round(Number(predictedVal) || 0),
          actual_sales: actualVal,
        });
      });
    }

    // Map 7-day dynamic XGBoost forecast
    const forecastMap = new Map();
    if (futureForecast && futureForecast.length > 0) {
      futureForecast.forEach((fc) => {
        forecastMap.set(fc.day, Math.round(Number(fc.predicted_sales)));
      });
    }

    const currentDay = simulationState?.simulated_day ?? 1;
    const baseDemand = Math.round(Number(simulationState?.daily_demand ?? 0));
    const maxDay = Math.max(7, currentDay, ...Array.from(historyMap.keys()));
    const chartPoints = [];

    for (let d = 1; d <= maxDay; d++) {
      const hist = historyMap.get(d);
      let predicted = forecastMap.get(d);
      if (predicted === undefined || predicted === null) {
        predicted = hist ? hist.predicted_sales : baseDemand;
      }

      const actual = hist ? hist.actual_sales : null;

      chartPoints.push({
        dayLabel: `Day ${d}`,
        simulated_day: d,
        predicted_sales: predicted,
        actual_sales: actual, // null if not user-evaluated or future day
      });
    }

    return chartPoints;
  }, [inventoryHistory, futureForecast, simulationState]);

  if (loading && !simulating) {
    return <LoadingSpinner message={`Loading simulation for Store #${selectedStoreId}...`} />;
  }

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* ── 1. Store Selection & Header ────────────────────────── */}
      <div className="p-5 rounded-xl bg-card border border-border space-y-4">
        {/* Top: Store Details Info */}
        <div className="flex items-center gap-4">
          <div className="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-emerald-500 dark:text-emerald-400">
            <Cpu className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h2 className="text-xl font-bold text-foreground">
                Store #{storeMeta?.store_id || selectedStoreId} Simulation
              </h2>
              {simulationState && (
                <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
                  Current Day: Day {simulatedDay}
                </span>
              )}
              {decision && <DecisionBadge decision={decision} size="sm" />}
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              Type {storeMeta?.store_type?.toUpperCase() || 'A'}
              {storeMeta?.assortment ? ` · Assortment ${storeMeta.assortment.toUpperCase()}` : ''}
              <span className="ml-2 text-muted-foreground">
                · Day-by-day inventory progression, sales deductions, and order deliveries.
              </span>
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
            id="sim-store-select"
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

          {/* Store Details Link Button */}
          <button
            onClick={() => onNavigateToStore && onNavigateToStore(selectedStoreId)}
            className="flex-1 min-w-[90px] flex items-center justify-center gap-1.5 px-3 py-2 bg-muted hover:bg-muted/80 text-foreground text-xs font-medium rounded-lg border border-border transition-colors shadow-sm"
          >
            <StoreIcon className="w-3.5 h-3.5 text-emerald-500 dark:text-emerald-400" />
            <span>Store</span>
          </button>

          {/* Run Day / Initialize Button */}
          {!simulationState ? (
            <button
              onClick={handleStartSimulation}
              disabled={simulating}
              className="flex-1 min-w-[140px] flex items-center justify-center gap-1.5 px-4 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-semibold rounded-lg transition-colors shadow-sm"
            >
              <PlayCircle className="w-3.5 h-3.5" />
              <span>Initialize Simulation</span>
            </button>
          ) : (
            <button
              onClick={handleOpenRunDayModal}
              disabled={simulating}
              className="flex-1 min-w-[100px] flex items-center justify-center gap-1.5 px-4 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-semibold rounded-lg transition-colors shadow-sm"
              title="Run next day with predicted or custom sales"
            >
              <FastForward className={`w-3.5 h-3.5 ${simulating ? 'animate-spin' : ''}`} />
              <span>Run Day</span>
            </button>
          )}

          {/* Reset Simulation Button */}
          <button
            onClick={handleReset}
            disabled={simulating || !simulationState}
            className="flex-1 min-w-[130px] flex items-center justify-center gap-1.5 px-3.5 py-2 bg-muted hover:bg-muted/80 disabled:opacity-50 text-foreground text-xs font-medium rounded-lg border border-border transition-colors shadow-sm"
            title="Reset simulation state"
          >
            <RotateCcw className="w-3.5 h-3.5 text-muted-foreground" />
            <span>Reset Simulation</span>
          </button>

          {/* Refresh Button */}
          <button
            onClick={() => fetchStoreSimulationData(selectedStoreId)}
            title="Reload without resetting"
            className="flex-1 min-w-[90px] flex items-center justify-center gap-1.5 px-3 py-2 bg-muted hover:bg-muted/80 text-foreground text-xs font-medium rounded-lg border border-border transition-colors shadow-sm"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-muted-foreground ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Alerts */}
      {error && <ErrorAlert message={error} onRetry={() => fetchStoreSimulationData(selectedStoreId)} />}
      {message && (
        <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" />
            <span className="font-medium text-emerald-600 dark:text-emerald-400">{message}</span>
          </div>
          <button onClick={() => setMessage(null)} className="text-muted-foreground hover:text-foreground text-[11px]">
            Dismiss
          </button>
        </div>
      )}

      {/* ── 2. Stock Summary ────────────────────────────────────── */}
      <div className="p-5 rounded-xl bg-card border border-border space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Layers className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
            <h3 className="text-sm font-semibold text-foreground">Stock Summary</h3>
          </div>
          <span className="text-xs text-muted-foreground">
            Day {simulatedDay} • Position: <strong className="text-foreground">{formatInteger(stockPosition)}</strong> units
          </span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="p-3.5 bg-muted/50 rounded-lg border border-border">
            <p className="text-[11px] text-muted-foreground">Current Stock</p>
            <p className="text-lg font-bold text-sky-600 dark:text-sky-400 mt-0.5">
              {formatInteger(currentStock)}
              <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
            </p>
            <p className="text-[10px] text-muted-foreground mt-0.5">Stock available now</p>
          </div>

          <div className="p-3.5 bg-muted/50 rounded-lg border border-border">
            <p className="text-[11px] text-muted-foreground">Incoming</p>
            <p className="text-lg font-bold text-indigo-600 dark:text-indigo-400 mt-0.5">
              {formatInteger(incomingStock)}
              <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
            </p>
            <p className="text-[10px] text-muted-foreground mt-0.5">Ordered, awaiting delivery</p>
          </div>

          <div className="p-3.5 bg-muted/50 rounded-lg border border-border">
            <p className="text-[11px] text-muted-foreground">Reorder Level</p>
            <p className="text-lg font-bold text-rose-600 dark:text-rose-400 mt-0.5">
              {formatInteger(reorderLevel)}
              <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
            </p>
            <p className="text-[10px] text-muted-foreground mt-0.5">Order trigger threshold</p>
          </div>

          <div className="p-3.5 bg-muted/50 rounded-lg border border-border">
            <p className="text-[11px] text-muted-foreground">Target Stock</p>
            <p className="text-lg font-bold text-emerald-600 dark:text-emerald-400 mt-0.5">
              {formatInteger(targetStock)}
              <span className="text-[11px] font-normal text-muted-foreground ml-1">units</span>
            </p>
            <p className="text-[10px] text-muted-foreground mt-0.5">Desired stock target</p>
          </div>
        </div>
      </div>

      {/* ── 3. Daily Sales & Demand Line Chart ───────────────────── */}
      <div className="p-5 rounded-xl bg-card border border-border space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
            <h3 className="text-sm font-semibold text-foreground">7-Day Sales &amp; Demand Forecast</h3>
          </div>
          <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-muted text-muted-foreground border border-border">
            {dailySalesChartData.length}-Day Timeline
          </span>
        </div>

        <div className="h-64 w-full">
          {dailySalesChartData.length > 0 ? (
            <div key={`sim-chart-${inventoryHistory.length}`} className="h-full chart-enter">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={dailySalesChartData} margin={{ top: 10, right: 20, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="hsl(var(--border))" opacity={0.6} />
                  <XAxis
                    dataKey="dayLabel"
                    stroke="#71717a"
                    tick={{ fontSize: 10 }}
                  />
                  <YAxis stroke="#71717a" tick={{ fontSize: 11 }} />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    formatter={(val, name) => [
                      val !== null && val !== undefined ? `${formatInteger(val)} units` : 'Not recorded',
                      name,
                    ]}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '6px' }} />
                  <Line
                    type="monotone"
                    dataKey="predicted_sales"
                    name="Predicted Demand (XGBoost)"
                    stroke="#10b981"
                    strokeWidth={2}
                    strokeDasharray="4 4"
                    dot={{ r: 3, fill: '#10b981' }}
                    activeDot={{ r: 5 }}
                    animationDuration={800}
                    animationEasing="ease-out"
                  />
                  <Line
                    type="monotone"
                    dataKey="actual_sales"
                    name="Actual Sales (Evaluated)"
                    stroke="#0284c7"
                    strokeWidth={2.5}
                    connectNulls={false}
                    dot={{ r: 4, fill: '#0284c7', strokeWidth: 2 }}
                    activeDot={{ r: 6 }}
                    animationDuration={1000}
                    animationEasing="ease-out"
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-full flex items-center justify-center text-xs text-muted-foreground">
              Click &quot;Run Day&quot; to evaluate daily sales and generate chart history.
            </div>
          )}
        </div>
      </div>

      {/* ── 4. Orders Table ─────────────────────────────────────── */}
      <div className="p-5 rounded-xl bg-card border border-border space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Truck className="w-4 h-4 text-indigo-500" />
            <h3 className="text-sm font-semibold text-foreground">Orders</h3>
          </div>
          <span className="text-xs text-muted-foreground">
            Total Incoming: <strong className="text-indigo-600 dark:text-indigo-400">{formatInteger(incomingStock)}</strong> units
          </span>
        </div>

        {pendingOrders.length > 0 ? (
          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-left text-xs">
              <thead className="bg-muted/50 text-[11px] font-semibold text-muted-foreground uppercase border-b border-border">
                <tr>
                  <th className="py-2.5 px-3">Order Units</th>
                  <th className="py-2.5 px-3">Order Day</th>
                  <th className="py-2.5 px-3">Arrival Day</th>
                  <th className="py-2.5 px-3">Delivery Time</th>
                  <th className="py-2.5 px-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {pendingOrders.map((ord) => (
                  <tr key={ord.id} className="hover:bg-muted/40 transition-colors">
                    <td className="py-2 px-3 font-semibold text-foreground">
                      +{formatInteger(ord.quantity)} units
                    </td>
                    <td className="py-2 px-3 text-muted-foreground">
                      Day {ord.orderDay}
                    </td>
                    <td className="py-2 px-3 font-mono text-indigo-600 dark:text-indigo-400">
                      Day {ord.arrivalDay}
                    </td>
                    <td className="py-2 px-3 text-muted-foreground">
                      {ord.deliveryTime} days
                    </td>
                    <td className="py-2 px-3">
                      <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/20">
                        In Transit
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-8 text-center text-xs text-muted-foreground bg-muted/20 rounded-lg border border-border">
            No pending orders
          </div>
        )}
      </div>

      {/* ── 5. Simulation History ───────────────────────────────── */}
      {inventoryHistory.length > 0 && (
        <div className="p-5 rounded-xl bg-card border border-border space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
              <h3 className="text-sm font-semibold text-foreground">Simulation History</h3>
            </div>
            <span className="text-xs text-muted-foreground">
              {inventoryHistory.length} Days Recorded
            </span>
          </div>

          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-left text-xs">
              <thead className="bg-muted/50 text-[11px] font-semibold text-muted-foreground uppercase border-b border-border">
                <tr>
                  <th className="py-2.5 px-3">Day</th>
                  <th className="py-2.5 px-3 text-right">Start Stock</th>
                  <th className="py-2.5 px-3 text-right">Sales / Demand</th>
                  <th className="py-2.5 px-3 text-right">Received</th>
                  <th className="py-2.5 px-3 text-right">End Stock</th>
                  <th className="py-2.5 px-3 text-right">Incoming</th>
                  <th className="py-2.5 px-3 text-right">Position</th>
                  <th className="py-2.5 px-3 text-right">Order Placed</th>
                  <th className="py-2.5 px-3">Decision</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {inventoryHistory.map((h) => (
                  <tr key={h.id || h.simulated_day} className="hover:bg-muted/40 transition-colors">
                    <td className="py-2 px-3 font-semibold text-foreground">
                      Day {h.simulated_day}
                    </td>
                    <td className="py-2 px-3 text-right font-mono text-muted-foreground">
                      {formatInteger(h.starting_stock)}
                    </td>
                    <td className="py-2 px-3 text-right font-mono">
                      {formatInteger(h.daily_demand)}
                    </td>
                    <td className="py-2 px-3 text-right font-mono text-indigo-600 dark:text-indigo-400">
                      {h.received_stock > 0 ? `+${formatInteger(h.received_stock)}` : '0'}
                    </td>
                    <td className="py-2 px-3 text-right font-mono font-bold text-sky-600 dark:text-sky-400">
                      {formatInteger(h.ending_stock)}
                    </td>
                    <td className="py-2 px-3 text-right font-mono text-muted-foreground">
                      {formatInteger(h.incoming_stock)}
                    </td>
                    <td className="py-2 px-3 text-right font-mono text-foreground font-medium">
                      {formatInteger(h.inventory_position)}
                    </td>
                    <td className="py-2 px-3 text-right font-mono text-amber-600 dark:text-amber-400 font-bold">
                      {h.order_placed_units > 0 ? `+${formatInteger(h.order_placed_units)}` : '0'}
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

      {/* ── Run Day Modal ───────────────────────────────────────── */}
      {isRunDayModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-card border border-border rounded-xl max-w-md w-full p-6 shadow-2xl space-y-5 animate-in fade-in zoom-in-95 duration-150">
            <div className="flex items-center justify-between border-b border-border pb-3">
              <div className="flex items-center gap-2">
                <FastForward className="w-5 h-5 text-emerald-500 dark:text-emerald-400" />
                <h3 className="text-base font-bold text-foreground">
                  Run Day {simulatedDay + 1}
                </h3>
              </div>
              <button
                onClick={() => setIsRunDayModalOpen(false)}
                className="p-1 text-muted-foreground hover:text-foreground rounded-lg transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleConfirmRunDay} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1.5">
                  Today&apos;s Sales (units)
                </label>
                <input
                  type="number"
                  min="0"
                  step="1"
                  autoFocus
                  required
                  value={enteredSales}
                  onChange={(e) => setEnteredSales(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-lg bg-muted border border-border text-sm text-foreground focus:outline-none focus:border-emerald-500 font-mono"
                  placeholder="e.g. 5595"
                />
                <p className="text-[11px] text-muted-foreground mt-1.5">
                  XGBoost Predicted: <strong className="text-emerald-600 dark:text-emerald-400">{enteredSales ? formatInteger(Number(enteredSales)) : 0} units</strong>. You can accept this or enter the actual sales figure.
                </p>
              </div>

              <div className="flex items-center justify-end gap-2 pt-3 border-t border-border">
                <button
                  type="button"
                  onClick={() => setIsRunDayModalOpen(false)}
                  className="px-3.5 py-2 text-xs font-medium text-muted-foreground hover:text-foreground rounded-lg border border-border transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={simulating}
                  className="flex items-center gap-1.5 px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold rounded-lg transition-colors shadow-sm disabled:opacity-50"
                >
                  <FastForward className="w-3.5 h-3.5" />
                  <span>Confirm &amp; Run Day</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
