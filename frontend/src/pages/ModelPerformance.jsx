import React, { useState, useEffect } from 'react';
import {
  BrainCircuit,
  TrendingUp,
  Cpu,
  BarChart3,
  Sparkles,
  Database,
  RefreshCw,
  Info,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  Cell,
} from 'recharts';
import api from '../services/api';
import LoadingSpinner from '../components/LoadingSpinner';
import ErrorAlert from '../components/ErrorAlert';
import StatCard from '../components/StatCard';

export default function ModelPerformance() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [modelData, setModelData] = useState(null);
  const [activeTab, setActiveTab] = useState('shap'); // 'shap' | 'gain' | 'features'

  const fetchModelPerformance = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getModelPerformance();
      setModelData(data);
    } catch (err) {
      console.error('Failed to load model performance metadata:', err);
      setError(err.response?.data?.detail || 'Failed to retrieve model performance data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchModelPerformance();
  }, []);

  if (loading) {
    return <LoadingSpinner message="Loading model performance & explainability metrics..." />;
  }

  if (error) {
    return <ErrorAlert message={error} onRetry={fetchModelPerformance} />;
  }

  if (!modelData) {
    return (
      <div className="p-8 text-center text-muted-foreground">
        No model metadata available.
      </div>
    );
  }

  // Format data for comparison chart
  const comparisonData = [
    {
      metric: 'MAE (Error)',
      Baseline: modelData.baseline_metrics.mae,
      Model: modelData.xgboost_metrics.mae,
      improvement: modelData.improvement_pct.mae,
    },
    {
      metric: 'RMSE (Error)',
      Baseline: modelData.baseline_metrics.rmse,
      Model: modelData.xgboost_metrics.rmse,
      improvement: modelData.improvement_pct.rmse,
    },
    {
      metric: 'WAPE %',
      Baseline: Number((modelData.baseline_metrics.wape * 100).toFixed(1)),
      Model: Number((modelData.xgboost_metrics.wape * 100).toFixed(1)),
      improvement: modelData.improvement_pct.wape,
    },
  ];

  // SHAP Chart data
  const shapData = (modelData.top_10_shap_features || []).map((item) => ({
    feature: item.feature,
    importance: Math.round(item.importance * 10) / 10,
  }));

  // Gain Chart data
  const gainData = (modelData.top_10_features_by_importance || []).map((item) => ({
    feature: item.feature,
    importance: Number((item.importance * 100).toFixed(2)),
  }));

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-card p-6 rounded-xl border border-border">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-bold text-foreground flex items-center gap-2">
              <BrainCircuit className="w-5 h-5 text-emerald-500 dark:text-emerald-400" />
              Model Performance & Explainability
            </h2>
            <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
              Active
            </span>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Evaluation metrics, baseline comparison, and feature importance attribution.
          </p>
        </div>

        <button
          onClick={fetchModelPerformance}
          className="self-start sm:self-auto flex items-center gap-2 px-3 py-2 text-xs font-medium text-foreground bg-muted hover:bg-muted/80 rounded-lg border border-border transition-colors"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh</span>
        </button>
      </div>

      {/* Model Benchmark Metric Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Forecast MAE"
          value={`${modelData.xgboost_metrics.mae.toFixed(1)}`}
          subtext={`Baseline: ${modelData.baseline_metrics.mae.toFixed(1)}`}
          trend={`+${modelData.improvement_pct.mae.toFixed(1)}% better`}
          icon={TrendingUp}
          color="emerald"
        />
        <StatCard
          title="Forecast RMSE"
          value={`${modelData.xgboost_metrics.rmse.toFixed(1)}`}
          subtext={`Baseline: ${modelData.baseline_metrics.rmse.toFixed(1)}`}
          trend={`+${modelData.improvement_pct.rmse.toFixed(1)}% better`}
          icon={BarChart3}
          color="sky"
        />
        <StatCard
          title="Weighted Error (WAPE)"
          value={`${(modelData.xgboost_metrics.wape * 100).toFixed(1)}%`}
          subtext={`Baseline: ${(modelData.baseline_metrics.wape * 100).toFixed(1)}%`}
          trend={`+${modelData.improvement_pct.wape.toFixed(1)}% better`}
          icon={Sparkles}
          color="indigo"
        />
        <StatCard
          title="Training Dataset"
          value={`${modelData.training_rows.toLocaleString()} rows`}
          subtext={`${modelData.n_features} features`}
          trend={`${modelData.n_trees_used} trees`}
          icon={Database}
          color="amber"
        />
      </div>

      {/* Baseline vs Model Comparison + Model Architecture */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Comparison Chart */}
        <div className="lg:col-span-2 p-5 rounded-xl bg-card border border-border flex flex-col justify-between">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-foreground flex items-center gap-2">
                <BarChart3 className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
                Forecast Error: Baseline vs Model
              </h3>
              <p className="text-xs text-muted-foreground">
                Evaluation on validation window ({modelData.validation_date_range?.[0]} to {modelData.validation_date_range?.[1]})
              </p>
            </div>
          </div>

          <div className="h-64 w-full chart-enter">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comparisonData} margin={{ top: 10, right: 20, left: -10, bottom: 0 }}>
                <XAxis dataKey="metric" stroke="#71717a" tick={{ fontSize: 12 }} />
                <YAxis stroke="#71717a" tick={{ fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: 'hsl(var(--card))',
                    borderColor: 'hsl(var(--border))',
                    color: 'hsl(var(--card-foreground))',
                    borderRadius: '8px',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '10px' }} />
                <Bar
                  dataKey="Baseline"
                  fill="#f43f5e"
                  radius={[4, 4, 0, 0]}
                  name="Historical Baseline"
                  animationDuration={800}
                  animationEasing="ease-out"
                />
                <Bar
                  dataKey="Model"
                  fill="#10b981"
                  radius={[4, 4, 0, 0]}
                  name="Forecast Model"
                  animationDuration={1000}
                  animationEasing="ease-out"
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Training Specs */}
        <div className="p-5 rounded-xl bg-card border border-border space-y-4">
          <h3 className="text-sm font-semibold text-foreground flex items-center gap-2">
            <Cpu className="w-4 h-4 text-sky-500 dark:text-sky-400" />
            Model Specifications
          </h3>

          <div className="space-y-2.5 text-xs">
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Algorithm</span>
              <span className="font-semibold text-foreground">{modelData.model_type}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Trees</span>
              <span className="font-semibold text-foreground">{modelData.n_trees_used}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Learning Rate</span>
              <span className="font-semibold text-foreground">
                {modelData.xgboost_params?.learning_rate || 0.05}
              </span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Max Depth</span>
              <span className="font-semibold text-foreground">
                {modelData.xgboost_params?.max_depth || 6}
              </span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Subsample / Colsample</span>
              <span className="font-semibold text-foreground">
                {modelData.xgboost_params?.subsample || 0.8} / {modelData.xgboost_params?.colsample_bytree || 0.8}
              </span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Training Time</span>
              <span className="font-semibold text-foreground">{modelData.training_time_seconds}s</span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-muted-foreground">Validation Rows</span>
              <span className="font-semibold text-foreground">
                {modelData.validation_rows.toLocaleString()}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Feature Importance & Explainability Tabs */}
      <div className="p-6 rounded-xl bg-card border border-border space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-border pb-4">
          <div>
            <h3 className="text-base font-semibold text-foreground flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-emerald-500 dark:text-emerald-400" />
              Feature Importance & Explainability
            </h3>
            <p className="text-xs text-muted-foreground mt-0.5">
              Key drivers behind daily store demand predictions.
            </p>
          </div>

          <div className="flex rounded-lg bg-muted p-1 border border-border">
            <button
              onClick={() => setActiveTab('shap')}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-all ${
                activeTab === 'shap'
                  ? 'bg-background text-foreground font-semibold shadow-sm'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              Feature Impact (SHAP)
            </button>
            <button
              onClick={() => setActiveTab('gain')}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-all ${
                activeTab === 'gain'
                  ? 'bg-background text-foreground font-semibold shadow-sm'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              Feature Gain %
            </button>
            <button
              onClick={() => setActiveTab('features')}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-all ${
                activeTab === 'features'
                  ? 'bg-background text-foreground font-semibold shadow-sm'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              All {modelData.n_features} Features
            </button>
          </div>
        </div>

        {activeTab === 'shap' && (
          <div className="space-y-4">
            <div className="flex items-center gap-2 text-xs text-muted-foreground bg-muted/60 p-3 rounded-lg border border-border">
              <Info className="w-4 h-4 text-sky-500 shrink-0" />
              <span>
                <strong>Feature Impact (SHAP):</strong> Measures the average magnitude of impact each feature has on daily demand predictions in units.
              </span>
            </div>

            <div key={`shap-${activeTab}`} className="h-72 w-full chart-enter">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={shapData}
                  layout="vertical"
                  margin={{ top: 5, right: 30, left: 90, bottom: 5 }}
                >
                  <XAxis type="number" stroke="#71717a" tick={{ fontSize: 11 }} />
                  <YAxis
                    type="category"
                    dataKey="feature"
                    stroke="#71717a"
                    tick={{ fontSize: 11 }}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'hsl(var(--card))',
                      borderColor: 'hsl(var(--border))',
                      color: 'hsl(var(--card-foreground))',
                      borderRadius: '8px',
                      fontSize: '12px',
                    }}
                    formatter={(value) => [`${value} impact`, 'Impact']}
                  />
                  <Bar
                    dataKey="importance"
                    fill="#38bdf8"
                    radius={[0, 4, 4, 0]}
                    animationDuration={900}
                    animationEasing="ease-out"
                  >
                    {shapData.map((entry, index) => (
                      <Cell
                        key={`cell-${index}`}
                        fill={index === 0 ? '#10b981' : index < 3 ? '#38bdf8' : '#6366f1'}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {activeTab === 'gain' && (
          <div className="space-y-4">
            <div className="flex items-center gap-2 text-xs text-muted-foreground bg-muted/60 p-3 rounded-lg border border-border">
              <Info className="w-4 h-4 text-emerald-500 shrink-0" />
              <span>
                <strong>Relative Gain:</strong> Relative contribution of each feature to the model's predictive splits.
              </span>
            </div>

            <div key={`gain-${activeTab}`} className="h-72 w-full chart-enter">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={gainData}
                  layout="vertical"
                  margin={{ top: 5, right: 30, left: 90, bottom: 5 }}
                >
                  <XAxis
                    type="number"
                    stroke="#71717a"
                    tick={{ fontSize: 11 }}
                    unit="%"
                  />
                  <YAxis
                    type="category"
                    dataKey="feature"
                    stroke="#71717a"
                    tick={{ fontSize: 11 }}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'hsl(var(--card))',
                      borderColor: 'hsl(var(--border))',
                      color: 'hsl(var(--card-foreground))',
                      borderRadius: '8px',
                      fontSize: '12px',
                    }}
                    formatter={(value) => [`${value}%`, 'Relative Gain']}
                  />
                  <Bar
                    dataKey="importance"
                    fill="#10b981"
                    radius={[0, 4, 4, 0]}
                    animationDuration={900}
                    animationEasing="ease-out"
                  >
                    {gainData.map((entry, index) => (
                      <Cell
                        key={`cell-gain-${index}`}
                        fill={index === 0 ? '#10b981' : index < 3 ? '#34d399' : '#059669'}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {activeTab === 'features' && (
          <div className="space-y-3">
            <p className="text-xs text-muted-foreground">
              Full list of {modelData.n_features} engineered features:
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
              {modelData.feature_columns.map((col, idx) => (
                <div
                  key={col}
                  className="flex items-center gap-2 p-2 rounded-lg bg-muted/60 border border-border text-xs"
                >
                  <span className="text-[10px] text-muted-foreground font-mono w-5">#{idx + 1}</span>
                  <span className="font-medium text-foreground truncate">{col}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
