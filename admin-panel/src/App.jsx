import React, { useState } from 'react';
import { Menu } from 'lucide-react';
import { Toaster } from 'react-hot-toast';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import Reservas from './pages/Reservas';
import Flota from './pages/Flota';
import Usuarios from './pages/Usuarios';
import Conductores from './pages/Conductores';
import Mensajes from './pages/Mensajes';
import Configuracion from './pages/Configuracion';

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
          </PrivateRoute>
        } />
      </Routes>
    </Router>
  );
}

export default App;
