/**
 * frontend/src/services/api.js
 *
 * Centralized API client using Axios to communicate with the FastAPI backend.
 * Uses VITE_API_BASE_URL when available or defaults to relative /api endpoint.
 */
import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

export const api = {
  /**
   * Health status check
   */
  async getHealth() {
    const response = await apiClient.get('/health');
    return response.data;
  },

  /**
   * List stores with pagination and search/filters
   */
  async getStores(params = {}) {
    const response = await apiClient.get('/stores', {
      params: {
        skip: params.skip || 0,
        limit: params.limit || 100,
        search: params.search || undefined,
        store_type: params.store_type || undefined,
        assortment: params.assortment || undefined,
        promo2: params.promo2 !== undefined && params.promo2 !== '' ? params.promo2 : undefined,
      },
    });
    return response.data;
  },

  /**
   * Get store metadata by ID
   */
  async getStore(storeId) {
    const response = await apiClient.get(`/stores/${storeId}`);
    return response.data;
  },

  /**
   * Get current inventory parameters for a store
   */
  async getStoreInventory(storeId) {
    const response = await apiClient.get(`/stores/${storeId}/inventory`);
    return response.data;
  },

  /**
   * Create or update store inventory parameters
   */
  async updateStoreInventory(storeId, config) {
    const response = await apiClient.put(`/stores/${storeId}/inventory`, config);
    return response.data;
  },

  /**
   * Get latest saved recommendation from PostgreSQL without recalculating or generating duplicate history records
   */
  async getLatestStoreRecommendation(storeId) {
    const response = await apiClient.get(`/stores/${storeId}/recommendation/latest`);
    return response.data;
  },

  /**
   * Explicitly evaluate store inventory, running XGBoost forecast + Phase 4 optimizer and saving 1 record
   */
  async evaluateStoreRecommendation(storeId) {
    const response = await apiClient.post(`/stores/${storeId}/evaluate`);
    return response.data;
  },

  /**
   * Legacy / direct calculate recommendation (calculates & saves to DB)
   */
  async getStoreRecommendation(storeId) {
    const response = await apiClient.get(`/stores/${storeId}/recommendation`);
    return response.data;
  },

  /**
   * Get time-series demand history with actual sales & predicted demand
   */
  async getStoreDemandHistory(storeId) {
    const response = await apiClient.get(`/stores/${storeId}/demand-history`);
    return response.data;
  },

  /**
   * Get dynamic 7-day multi-day demand forecast from XGBoost
   */
  async getStore7DayForecast(storeId, startDay = 1) {
    const response = await apiClient.get(`/stores/${storeId}/forecast`, {
      params: { start_day: startDay },
    });
    return response.data;
  },

  /**
   * Get historical recommendation runs for a single store
   */
  async getStoreRecommendationsHistory(storeId, limit = 50) {
    const response = await apiClient.get(`/stores/${storeId}/recommendations`, {
      params: { limit },
    });
    return response.data;
  },

  /**
   * Get global historical recommendations across all stores with filters
   */
  async getAllRecommendations(params = {}) {
    const response = await apiClient.get('/recommendations', {
      params: {
        skip: params.skip || 0,
        limit: params.limit || 50,
        store_id: params.store_id || undefined,
        decision: params.decision || undefined,
      },
    });
    return response.data;
  },

  /**
   * Start automated asynchronous batch inventory evaluation for all stores
   */
  async evaluateBatchRecommendations() {
    const response = await apiClient.post('/recommendations/batch');
    return response.data;
  },

  /**
   * Start async batch job
   */
  async startBatchJob() {
    const response = await apiClient.post('/recommendations/batch');
    return response.data;
  },

  /**
   * Get async batch job status and progress
   */
  async getBatchJobStatus(jobId) {
    const response = await apiClient.get(`/recommendations/batch/${jobId}`);
    return response.data;
  },

  /**
   * Get lightweight aggregated dashboard KPIs across all evaluated stores.
   * Supports optional store_type and assortment filter params.
   * Never returns individual store records — safe for 1,115+ store datasets.
   */
  async getNetworkSummary(params = {}) {
    const response = await apiClient.get('/recommendations/network-summary', {
      params: {
        store_type: params.store_type || undefined,
        assortment: params.assortment || undefined,
      },
    });
    return response.data;
  },


  /**
   * Get XGBoost model training metrics, baseline comparison, and SHAP explainability values
   */
  async getModelPerformance() {
    const response = await apiClient.get('/model/performance');
    return response.data;
  },

  /**
   * Simulation: Get global or store-specific simulation status summary
   */
  async getSimulationStatus(params = {}) {
    const response = await apiClient.get('/simulation/status', { params });
    return response.data;
  },

  /**
   * Simulation: Get single store simulation state and active orders
   */
  async getStoreSimulation(storeId) {
    const response = await apiClient.get(`/simulation/store/${storeId}`);
    return response.data;
  },

  /**
   * Simulation: Initialize simulation for one store or all stores
   */
  async initializeSimulation(payload = {}) {
    const response = await apiClient.post('/simulation/initialize', payload);
    return response.data;
  },

  /**
   * Simulation: Advance simulation by N days (default 1)
   */
  async advanceSimulation(payload = {}) {
    const response = await apiClient.post('/simulation/advance', payload);
    return response.data;
  },

  /**
   * Simulation: Reset simulation state and history without altering models or configs
   */
  async resetSimulation(payload = {}) {
    const response = await apiClient.post('/simulation/reset', payload);
    return response.data;
  },

  /**
   * Simulation: Get daily simulated inventory history log for a store
   */
  async getStoreInventoryHistory(storeId, limit = 100) {
    const response = await apiClient.get(`/stores/${storeId}/inventory-history`, {
      params: { limit },
    });
    return response.data;
  },
};

export default api;
