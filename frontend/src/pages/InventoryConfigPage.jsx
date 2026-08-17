import React, { useState, useEffect } from 'react';
import {
  Package,
  Save,
  CheckCircle2,
  RefreshCw,
  ArrowRight,
  AlertTriangle,
  Store as StoreIcon,
} from 'lucide-react';
import api from '../services/api';
import LoadingSpinner from '../components/LoadingSpinner';
import ErrorAlert from '../components/ErrorAlert';

export default function InventoryConfigPage({
  selectedStoreId,
  onSelectStore,
  onNavigateToStore,
  stores = [],
}) {
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const [formData, setFormData] = useState({
    current_inventory: 0,
    on_order_inventory: 0,
    lead_time_days: 7,
    service_level: 0.95,
    review_period_days: 7,
  });

  const [formErrors, setFormErrors] = useState({});

  const loadStoreConfig = async (storeId) => {
    try {
      setLoading(true);
      setError(null);

      let currentStockVal = 0;
      let incomingStockVal = 0;
      let leadTimeVal = 7;
      let serviceLevelVal = 0.95;
      let reviewPeriodVal = 7;

      // Load inventory config first
      try {
        const inv = await api.getStoreInventory(storeId);
        currentStockVal = inv.current_inventory;
        incomingStockVal = inv.on_order_inventory;
        leadTimeVal = inv.lead_time_days;
        serviceLevelVal = inv.service_level;
        reviewPeriodVal = inv.review_period_days;
      } catch (invErr) {
        // no config yet
      }

      // Override stock values with simulation state if available (single source of truth)
      try {
        const sim = await api.getStoreSimulation(storeId);
        if (sim) {
          currentStockVal = sim.current_stock;
          incomingStockVal = sim.incoming_stock;
        }
      } catch (simErr) {
        // simulation not initialized yet
      }

      setFormData({
        current_inventory: currentStockVal,
        on_order_inventory: incomingStockVal,
        lead_time_days: leadTimeVal,
        service_level: serviceLevelVal,
        review_period_days: reviewPeriodVal,
      });
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error loading store settings');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedStoreId) loadStoreConfig(selectedStoreId);
  }, [selectedStoreId]);

  const validate = () => {
    const errors = {};
    if (formData.current_inventory < 0 || isNaN(formData.current_inventory))
      errors.current_inventory = 'Stock must be 0 or greater.';
    if (formData.on_order_inventory < 0 || isNaN(formData.on_order_inventory))
      errors.on_order_inventory = 'Incoming stock must be 0 or greater.';
    if (formData.lead_time_days <= 0 || isNaN(formData.lead_time_days))
      errors.lead_time_days = 'Delivery time must be greater than 0.';
    if (formData.review_period_days < 0 || isNaN(formData.review_period_days))
      errors.review_period_days = 'Check cycle must be 0 or greater.';
    setFormErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleInputChange = (field, value) => {
    setFormData((prev) => ({ ...prev, [field]: parseFloat(value) || 0 }));
    if (formErrors[field]) setFormErrors((prev) => ({ ...prev, [field]: null }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validate()) return;

    try {
      setSubmitting(true);
      setError(null);

      // 1. Save inventory settings
      await api.updateStoreInventory(selectedStoreId, {
        current_inventory: Math.round(Number(formData.current_inventory) || 0),
        on_order_inventory: Math.round(Number(formData.on_order_inventory) || 0),
        lead_time_days: Number(formData.lead_time_days),
        service_level: Number(formData.service_level),
        review_period_days: Number(formData.review_period_days),
      });

      // 2. Run evaluation
      await api.evaluateStoreRecommendation(selectedStoreId);

      // 3. Navigate to Store page on success
      onNavigateToStore(selectedStoreId);
    } catch (err) {
      // Stay on page and show error
      setError(err.response?.data?.detail || err.message || 'Failed to save and evaluate. Please try again.');
      setSubmitting(false);
    }
  };

  const currentStore = stores.find((s) => s.store_id === selectedStoreId);

  if (loading) {
    return <LoadingSpinner message={`Loading inventory for Store #${selectedStoreId}...`} />;
  }

  return (
    <div className="space-y-6 max-w-3xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-5 rounded-xl bg-card border border-border">
        <div className="flex items-center gap-4">
          <div className="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-emerald-500 dark:text-emerald-400">
            <Package className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-foreground">Inventory</h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              {currentStore
                ? `Store #${currentStore.store_id} · Type ${currentStore.store_type?.toUpperCase()}`
                : `Store #${selectedStoreId}`}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="inv-store-select" className="text-xs text-muted-foreground font-medium whitespace-nowrap">
            Store:
          </label>
          <select
            id="inv-store-select"
            value={selectedStoreId}
            onChange={(e) => onSelectStore(parseInt(e.target.value, 10))}
            className="bg-muted border border-border text-xs text-foreground rounded-lg px-3 py-2 focus:outline-none focus:border-emerald-500"
          >
            {stores.map((s) => (
              <option key={s.store_id} value={s.store_id}>
                Store #{s.store_id} ({s.store_type?.toUpperCase()})
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Error */}
      {error && <ErrorAlert message={error} />}

      {/* Form */}
      <div className="p-6 rounded-xl bg-card border border-border">
        <form onSubmit={handleSubmit} className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">

            {/* Stock */}
            <div>
              <label className="block text-sm font-semibold text-foreground mb-1.5">
                Stock <span className="text-rose-500">*</span>
              </label>
              <input
                type="number"
                min="0"
                step="1"
                id="inv-stock"
                value={formData.current_inventory}
                onChange={(e) => handleInputChange('current_inventory', e.target.value)}
                className={`w-full px-3.5 py-2.5 rounded-lg bg-muted border text-sm text-foreground focus:outline-none transition-colors ${
                  formErrors.current_inventory
                    ? 'border-rose-500 focus:border-rose-400'
                    : 'border-border focus:border-emerald-500'
                }`}
                placeholder="e.g. 32379"
              />
              {formErrors.current_inventory ? (
                <p className="text-[11px] text-rose-500 mt-1 flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3" /> {formErrors.current_inventory}
                </p>
              ) : (
                <p className="text-[11px] text-muted-foreground mt-1">Units physically available on hand</p>
              )}
            </div>

            {/* Incoming */}
            <div>
              <label className="block text-sm font-semibold text-foreground mb-1.5">
                Incoming <span className="text-rose-500">*</span>
              </label>
              <input
                type="number"
                min="0"
                step="1"
                id="inv-incoming"
                value={formData.on_order_inventory}
                onChange={(e) => handleInputChange('on_order_inventory', e.target.value)}
                className={`w-full px-3.5 py-2.5 rounded-lg bg-muted border text-sm text-foreground focus:outline-none transition-colors ${
                  formErrors.on_order_inventory
                    ? 'border-rose-500 focus:border-rose-400'
                    : 'border-border focus:border-emerald-500'
                }`}
                placeholder="e.g. 0"
              />
              {formErrors.on_order_inventory ? (
                <p className="text-[11px] text-rose-500 mt-1 flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3" /> {formErrors.on_order_inventory}
                </p>
              ) : (
                <p className="text-[11px] text-muted-foreground mt-1">Stock already ordered and on its way</p>
              )}
            </div>

            {/* Delivery Time */}
            <div>
              <label className="block text-sm font-semibold text-foreground mb-1.5">
                Delivery Time <span className="text-rose-500">*</span>
              </label>
              <div className="relative">
                <input
                  type="number"
                  min="0.5"
                  step="0.5"
                  id="inv-lead-time"
                  value={formData.lead_time_days}
                  onChange={(e) => handleInputChange('lead_time_days', e.target.value)}
                  className={`w-full px-3.5 py-2.5 rounded-lg bg-muted border text-sm text-foreground focus:outline-none transition-colors pr-16 ${
                    formErrors.lead_time_days
                      ? 'border-rose-500 focus:border-rose-400'
                      : 'border-border focus:border-emerald-500'
                  }`}
                  placeholder="e.g. 7"
                />
                <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">days</span>
              </div>
              {formErrors.lead_time_days ? (
                <p className="text-[11px] text-rose-500 mt-1 flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3" /> {formErrors.lead_time_days}
                </p>
              ) : (
                <p className="text-[11px] text-muted-foreground mt-1">How long it takes for orders to arrive</p>
              )}
            </div>

            {/* Service Target */}
            <div>
              <label className="block text-sm font-semibold text-foreground mb-1.5">
                Service Target <span className="text-rose-500">*</span>
              </label>
              <select
                id="inv-service-level"
                value={formData.service_level}
                onChange={(e) => handleInputChange('service_level', e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-lg bg-muted border border-border text-sm text-foreground focus:outline-none focus:border-emerald-500"
              >
                <option value={0.90}>90% — Standard products</option>
                <option value={0.95}>95% — Recommended</option>
                <option value={0.975}>97.5% — High priority items</option>
                <option value={0.99}>99% — Critical essentials</option>
              </select>
              <p className="text-[11px] text-muted-foreground mt-1">How often stock should be available when customers need it</p>
            </div>

            {/* Check Cycle */}
            <div className="md:col-span-2">
              <label className="block text-sm font-semibold text-foreground mb-1.5">
                Check Cycle <span className="text-rose-500">*</span>
              </label>
              <div className="relative max-w-xs">
                <input
                  type="number"
                  min="0"
                  step="1"
                  id="inv-review-period"
                  value={formData.review_period_days}
                  onChange={(e) => handleInputChange('review_period_days', e.target.value)}
                  className={`w-full px-3.5 py-2.5 rounded-lg bg-muted border text-sm text-foreground focus:outline-none transition-colors pr-16 ${
                    formErrors.review_period_days
                      ? 'border-rose-500 focus:border-rose-400'
                      : 'border-border focus:border-emerald-500'
                  }`}
                  placeholder="e.g. 7"
                />
                <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">days</span>
              </div>
              {formErrors.review_period_days ? (
                <p className="text-[11px] text-rose-500 mt-1 flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3" /> {formErrors.review_period_days}
                </p>
              ) : (
                <p className="text-[11px] text-muted-foreground mt-1">How often inventory levels are checked and reviewed</p>
              )}
            </div>
          </div>

          {/* Submit */}
          <div className="pt-4 border-t border-border flex items-center justify-between gap-4">
            <p className="text-xs text-muted-foreground">
              Saving will run a new reorder evaluation and open the Store page.
            </p>
            <button
              type="submit"
              id="save-evaluate-btn"
              disabled={submitting}
              className="flex items-center gap-2 px-6 py-2.5 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 disabled:cursor-not-allowed text-white font-bold text-sm rounded-lg transition-colors shadow-sm shrink-0"
            >
              {submitting ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin" />
                  <span>Saving & Evaluating...</span>
                </>
              ) : (
                <>
                  <Save className="w-4 h-4" />
                  <span>SAVE &amp; EVALUATE</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>

      {/* Quick link to Store page */}
      <div className="flex justify-center">
        <button
          onClick={() => onNavigateToStore(selectedStoreId)}
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          <StoreIcon className="w-3.5 h-3.5" />
          <span>View Store #{selectedStoreId} without saving</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
}
