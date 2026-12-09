import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock } from 'lucide-react';
import api from '../services/api';

export function mensajeLogin(err) {
  const status = err?.response?.status;
  const url = err?.config?.url || '';
  if (status === 401 && url.includes('token/pair')) return 'Correo o contraseña incorrectos.';
  if (status === 401) return 'Tu usuario no tiene permisos de administrador.';
  if (!err?.response) return 'No hay conexión con el servidor. Verifica tu internet o intenta en unos minutos.';
  if (status >= 500) return 'El servidor tuvo un problema. Intenta nuevamente en unos minutos.';
  return 'No se pudo iniciar sesión. Intenta nuevamente.';
}

const Login = () => {
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      // Usando el endpoint por defecto de django-ninja-jwt (NinjaExtraAPI)
      const response = await api.post('token/pair', { email: email.trim(), password }, { sinRedireccion: true });
      const token = response.data.access;

      // Comprobar que la cuenta tenga rol de administrador antes de entrar
      await api.get('/admin/dashboard/stats/', {
        headers: { Authorization: `Bearer ${token}` },
        sinRedireccion: true,
      });

      localStorage.setItem('accessToken', token);
      navigate('/');
    } catch (err) {
      console.error("Error de login:", err);
      setError(mensajeLogin(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-100 flex items-center justify-center p-4">
      <div className="bg-white max-w-md w-full p-8 rounded-2xl shadow-xl border border-slate-200">
        <div className="flex flex-col items-center mb-8">
          <div className="w-16 h-16 bg-blue-900 rounded-full flex items-center justify-center text-white mb-4 shadow-lg">
            <Lock size={32} />
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Acceso Administrativo</h1>
          <p className="text-slate-500 text-sm mt-1">Multiservicios Grijalva</p>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-lg text-sm text-center">
            {error}
          </div>
        )}

        <form onSubmit={handleLogin} className="space-y-6">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-2">Correo Electrónico (Usuario)</label>
            <input 
              type="text" 
              className="w-full px-4 py-3 rounded-lg border border-slate-300 focus:ring-2 focus:ring-blue-600 focus:border-transparent outline-none transition-all"
              placeholder="admin@grijalva.pe"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-2">Contraseña</label>
            <input 
              type="password" 
              className="w-full px-4 py-3 rounded-lg border border-slate-300 focus:ring-2 focus:ring-blue-600 focus:border-transparent outline-none transition-all"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          <button 
            type="submit"
            disabled={loading}
            className={`w-full text-white font-bold py-3 px-4 rounded-lg shadow-md transition-colors ${loading ? 'bg-slate-400' : 'bg-blue-900 hover:bg-blue-800'}`}
          >
            {loading ? 'Verificando...' : 'Ingresar al Panel'}
          </button>
        </form>
      </div>
    </div>
  );
};

export default Login;
