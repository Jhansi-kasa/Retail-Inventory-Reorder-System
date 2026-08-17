import React, { useState, useEffect } from 'react';
import Navbar from './components/Navbar';
import Sidebar from './components/Sidebar';
import Dashboard from './pages/Dashboard';
import StoreDetails from './pages/StoreDetails';
import StoreSimulation from './pages/StoreSimulation';
import InventoryConfigPage from './pages/InventoryConfigPage';
import RecommendationHistory from './pages/RecommendationHistory';
import ModelPerformance from './pages/ModelPerformance';
import api from './services/api';

export default function App() {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [selectedStoreId, setSelectedStoreId] = useState(1);
  const [stores, setStores] = useState([]);
  const [health, setHealth] = useState(null);

  // ── Dark mode: read from localStorage, default to dark ──
  const [isDark, setIsDark] = useState(() => {
    const saved = localStorage.getItem('theme');
    if (saved !== null) return saved === 'dark';
    return true; // default to dark
  });

  // Apply or remove the `dark` class on <html> whenever isDark changes
  useEffect(() => {
    const root = document.documentElement;
    if (isDark) {
      root.classList.add('dark');
      localStorage.setItem('theme', 'dark');
    } else {
      root.classList.remove('dark');
      localStorage.setItem('theme', 'light');
    }
  }, [isDark]);

  const toggleTheme = () => setIsDark((prev) => !prev);

  // Fetch backend health and initial stores on load
  const checkHealthAndStores = async () => {
    try {
      const healthData = await api.getHealth();
      setHealth(healthData);
    } catch (err) {
      console.warn('Backend health check failed:', err);
      setHealth({ status: 'error', model_loaded: false });
    }

    try {
      const storeData = await api.getStores({ skip: 0, limit: 100 });
      if (storeData.stores && storeData.stores.length > 0) {
        setStores(storeData.stores);
        if (!selectedStoreId) {
          setSelectedStoreId(storeData.stores[0].store_id);
        }
      }
    } catch (err) {
      console.warn('Failed to load stores:', err);
    }
  };

  useEffect(() => {
    checkHealthAndStores();
  }, []);

  // Navigate to Store page for a given store
  const handleSelectStore = (storeId) => {
    setSelectedStoreId(storeId);
    setActiveTab('store-details');
  };

  // Navigate to Inventory page for a given store
  const handleNavigateToInventory = (storeId) => {
    setSelectedStoreId(storeId);
    setActiveTab('inventory');
  };

  // Navigate to Simulation page for a given store
  const handleNavigateToSimulation = (storeId) => {
    setSelectedStoreId(storeId);
    setActiveTab('store-simulation');
  };

  // Navigate to History page
  const handleNavigateToHistory = () => {
    setActiveTab('history');
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col font-sans">
      <Navbar
        health={health}
        onRefreshHealth={checkHealthAndStores}
        isDark={isDark}
        onToggleTheme={toggleTheme}
      />

      <div className="flex-1 flex overflow-hidden">
        <Sidebar
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          selectedStoreId={selectedStoreId}
          stores={stores}
        />

        <main className="flex-1 overflow-y-auto p-6 md:p-8 bg-background">
          {activeTab === 'dashboard' && (
            <Dashboard onSelectStore={handleSelectStore} />
          )}

          {activeTab === 'store-details' && (
            <StoreDetails
              selectedStoreId={selectedStoreId}
              onSelectStore={setSelectedStoreId}
              onNavigateToInventory={handleNavigateToInventory}
              onNavigateToSimulation={handleNavigateToSimulation}
              onNavigateToHistory={handleNavigateToHistory}
              stores={stores}
            />
          )}

          {activeTab === 'store-simulation' && (
            <StoreSimulation
              selectedStoreId={selectedStoreId}
              onSelectStore={setSelectedStoreId}
              onNavigateToStore={handleSelectStore}
              stores={stores}
            />
          )}

          {(activeTab === 'inventory' || activeTab === 'settings') && (
            <InventoryConfigPage
              selectedStoreId={selectedStoreId}
              onSelectStore={setSelectedStoreId}
              onNavigateToStore={handleSelectStore}
              stores={stores}
            />
          )}

          {activeTab === 'history' && (
            <RecommendationHistory
              onSelectStore={setSelectedStoreId}
              onViewStoreDetails={handleSelectStore}
              stores={stores}
            />
          )}

          {activeTab === 'model-performance' && (
            <ModelPerformance />
          )}
        </main>
      </div>
    </div>
  );
}
