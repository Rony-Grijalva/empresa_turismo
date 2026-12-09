import React, { useEffect } from 'react';
import { NavLink, useNavigate, useLocation } from 'react-router-dom';
import { LayoutDashboard, LogOut, Settings, Users, Bus, Calendar, Mail, UserCircle, X } from 'lucide-react';

const ENLACES = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/reservas', label: 'Reservas', icon: Calendar },
  { to: '/flota', label: 'Flota y Mantenimiento', icon: Bus },
  { to: '/usuarios', label: 'Usuarios', icon: Users },
  { to: '/conductores', label: 'Conductores', icon: UserCircle },
  { to: '/mensajes', label: 'Mensajes', icon: Mail },
  { to: '/configuracion', label: 'Configuración', icon: Settings },
];

const Sidebar = ({ abierto = false, onCerrar = () => {} }) => {
  const navigate = useNavigate();
  const location = useLocation();

  // En celular, cerrar el menú al cambiar de página
  useEffect(() => {
    onCerrar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.pathname]);

  const handleLogout = () => {
    localStorage.removeItem('accessToken');
    // Si hubiera un AuthContext, aquí se despacharía el LOGOUT.
    navigate('/login');
  };

  return (
    <>
      {/* Fondo oscuro al abrir el menú en celular */}
      <div
        className={`fixed inset-0 z-40 bg-black/50 lg:hidden transition-opacity ${abierto ? 'opacity-100' : 'opacity-0 pointer-events-none'}`}
        onClick={onCerrar}
        aria-hidden="true"
      />

      <aside
        className={`fixed inset-y-0 left-0 z-50 w-64 h-screen bg-slate-900 text-slate-300 flex flex-col shadow-2xl transform transition-transform duration-300 lg:sticky lg:top-0 lg:translate-x-0 lg:flex-shrink-0 ${abierto ? 'translate-x-0' : '-translate-x-full'}`}
      >
        <div className="p-6 border-b border-slate-800 flex items-start justify-between">
          <div>
            <h1 className="text-xl font-bold text-white tracking-wider uppercase">Grijalva Admin</h1>
            <p className="text-xs text-slate-500 mt-1">Panel Administrativo</p>
          </div>
          <button
            type="button"
            onClick={onCerrar}
            className="lg:hidden p-1 -mr-2 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white"
            aria-label="Cerrar menú"
          >
            <X size={22} />
          </button>
        </div>

        <nav className="flex-1 py-6 overflow-y-auto">
          <ul className="space-y-2 px-4">
            {ENLACES.map(({ to, label, icon: Icono }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  end={to === '/'}
                  className={({ isActive }) => `flex items-center gap-3 px-4 py-3 rounded-lg transition-colors ${isActive ? 'bg-slate-800 text-white' : 'hover:bg-slate-800 hover:text-white'}`}
                >
                  <Icono size={20} />
                  <span>{label}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <div className="p-4 border-t border-slate-800">
          <button 
            onClick={handleLogout}
            className="flex items-center gap-3 px-4 py-3 w-full rounded-lg hover:bg-red-900/50 hover:text-red-400 transition-colors"
          >
            <LogOut size={20} />
            <span>Cerrar Sesión</span>
          </button>
        </div>
      </aside>
    </>
  );
};

export default Sidebar;
