import React, { Suspense, lazy, useState } from 'react';
import { Menu } from 'lucide-react';
import { Toaster } from 'react-hot-toast';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Login from './pages/Login';
// Cada sección se descarga solo cuando se abre: el panel carga más rápido.
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Reservas = lazy(() => import('./pages/Reservas'));
const Flota = lazy(() => import('./pages/Flota'));
const Usuarios = lazy(() => import('./pages/Usuarios'));
const Conductores = lazy(() => import('./pages/Conductores'));
const Mensajes = lazy(() => import('./pages/Mensajes'));
const Configuracion = lazy(() => import('./pages/Configuracion'));

const Cargando = () => (
  <div className="flex items-center justify-center py-20 text-gray-500" role="status">Cargando…</div>
);

const AdminLayout = ({ children }) => {
  const [sidebarAbierto, setSidebarAbierto] = useState(false);

  return (
    <div className="flex min-h-screen bg-slate-50 font-sans">
      <Toaster position="top-right" />
      <Sidebar abierto={sidebarAbierto} onCerrar={() => setSidebarAbierto(false)} />
      <div className="flex-1 min-w-0 overflow-x-hidden overflow-y-auto">
        {/* Barra superior solo en celular/tablet */}
        <header className="lg:hidden sticky top-0 z-30 flex items-center gap-3 bg-slate-900 text-white px-4 h-14 shadow-md">
          <button
            type="button"
            onClick={() => setSidebarAbierto(true)}
            className="p-2 -ml-2 rounded-lg hover:bg-slate-800"
            aria-label="Abrir menú"
          >
            <Menu size={24} />
          </button>
          <span className="font-bold tracking-wider uppercase text-sm">Grijalva Admin</span>
        </header>
        {children}
      </div>
    </div>
  );
};

const PrivateRoute = ({ children }) => {
  const token = localStorage.getItem('accessToken');
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return <AdminLayout>{children}</AdminLayout>;
};

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/login" element={<Login />} />
        
        {/* Rutas protegidas */}
        <Route path="/*" element={
          <PrivateRoute>
            <Suspense fallback={<Cargando />}>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/reservas" element={<Reservas />} />
              <Route path="/flota" element={<Flota />} />
              <Route path="/usuarios" element={<Usuarios />} />
              <Route path="/conductores" element={<Conductores />} />
              <Route path="/mensajes" element={<Mensajes />} />
              <Route path="/configuracion" element={<Configuracion />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
            </Suspense>
          </PrivateRoute>
        } />
      </Routes>
    </Router>
  );
}

export default App;
