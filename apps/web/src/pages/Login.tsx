import React, { useState, createContext, useContext, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { apiJson } from '../lib/apiClient';

interface LoginFormData {
  username: string;
  password: string;
}

interface User {
  id: number;
  username: string;
  email: string;
  full_name: string;
  role: string;
}

interface LoginResponse {
  access_token: string;
  user: User;
}

const demoLoginEnabled = import.meta.env.VITE_FINSIGHT_DEMO_AUTO_LOGIN !== '0';
const demoUsername = import.meta.env.VITE_FINSIGHT_DEMO_USERNAME || 'admin';
const demoPassword = import.meta.env.VITE_FINSIGHT_DEMO_PASSWORD || 'Admin@123456';

export function LoginPage() {
  const [formData, setFormData] = useState<LoginFormData>({
    username: demoLoginEnabled ? demoUsername : '',
    password: demoLoginEnabled ? demoPassword : '',
  });
  const [error, setError] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const data = await apiJson<LoginResponse>('/api/auth/login', {
        method: 'POST',
        body: formData,
      });

      // 保存令牌和用户信息
      localStorage.setItem('access_token', data.access_token);
      localStorage.setItem('user', JSON.stringify(data.user));

      // 跳转到主页
      navigate('/');
    } catch (err) {
      setError(err instanceof Error ? err.message : '登录失败，请重试');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-blue-50 to-indigo-100">
      <div className="max-w-md w-full space-y-8 bg-white p-10 rounded-xl shadow-2xl">
        {/* Logo和标题 */}
        <div className="text-center">
          <h1 className="text-4xl font-bold text-gray-900 mb-2">FinSight</h1>
          <p className="text-gray-600">财报智能分析平台</p>
          {demoLoginEnabled && (
            <div className="mt-4 bg-blue-50 border border-blue-200 px-4 py-2 rounded-lg">
              <p className="text-sm text-blue-700">
                🎯 <strong>展示模式</strong>：账号密码已自动填充，点击登录即可
              </p>
            </div>
          )}
        </div>

        {/* 登录表单 */}
        <form className="mt-8 space-y-6" onSubmit={handleSubmit}>
          {error && (
            <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg">
              {error}
            </div>
          )}

          <div className="space-y-4">
            <div>
              <label htmlFor="username" className="block text-sm font-medium text-gray-700 mb-2">
                用户名
              </label>
              <input
                id="username"
                name="username"
                type="text"
                required
                value={formData.username}
                onChange={(e) => setFormData({ ...formData, username: e.target.value })}
                className="appearance-none relative block w-full px-3 py-2 border border-gray-300 placeholder-gray-500 text-gray-900 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                placeholder="请输入用户名"
              />
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium text-gray-700 mb-2">
                密码
              </label>
              <input
                id="password"
                name="password"
                type="password"
                required
                value={formData.password}
                onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                className="appearance-none relative block w-full px-3 py-2 border border-gray-300 placeholder-gray-500 text-gray-900 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                placeholder="请输入密码"
              />
            </div>
          </div>

          <div>
            <button
              type="submit"
              disabled={loading}
              className="group relative w-full flex justify-center py-3 px-4 border border-transparent text-sm font-medium rounded-lg text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              {loading ? '登录中...' : '登录'}
            </button>
          </div>
        </form>

        <div className="mt-6 border-t border-gray-200 pt-6">
          <div className="rounded-lg overflow-hidden shadow-lg">
            <video
              controls
              playsInline
              preload="metadata"
              className="w-full"
              poster="/videos/finsight-login-20260608-poster.jpg?v=20260608"
            >
              <source src="/videos/finsight-login-mobile-20260608.mp4?v=20260608" type="video/mp4" />
              您的浏览器不支持视频播放
            </video>
          </div>
          <p className="text-xs text-gray-500 text-center mt-3">
            观看视频了解FinSight的强大功能
          </p>
        </div>

        {/* 版本信息 */}
        <div className="text-center text-xs text-gray-400 mt-4">
          FinSight v2.0 - 企业级财务分析系统
        </div>
      </div>
    </div>
  );
}

// 认证上下文Provider
interface AuthContextType {
  user: User | null;
  token: string | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  hasPermission: (permission: string) => boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    // 从localStorage恢复登录状态
    const savedToken = localStorage.getItem('access_token');
    const savedUser = localStorage.getItem('user');

    if (savedToken && savedUser) {
      setToken(savedToken);
      setUser(JSON.parse(savedUser));
    }
  }, []);

  const login = async (username: string, password: string) => {
    const data = await apiJson<LoginResponse>('/api/auth/login', {
      method: 'POST',
      body: { username, password },
    });

    setToken(data.access_token);
    setUser(data.user);
    localStorage.setItem('access_token', data.access_token);
    localStorage.setItem('user', JSON.stringify(data.user));
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    localStorage.removeItem('access_token');
    localStorage.removeItem('user');
  };

  const hasPermission = (permission: string): boolean => {
    if (!user) return false;

    const rolePermissions: Record<string, string[]> = {
      super_admin: ['*'],
      admin: ['user.manage', 'report.*', 'company.*', 'audit.view'],
      analyst: ['report.create', 'report.edit', 'report.view', 'company.view'],
      reviewer: ['report.view', 'report.review', 'company.view'],
      viewer: ['report.view', 'company.view'],
    };

    const permissions = rolePermissions[user.role] || [];
    return permissions.includes('*') || permissions.includes(permission) ||
           permissions.some(p => p.endsWith('.*') && permission.startsWith(p.slice(0, -2)));
  };

  return (
    <AuthContext.Provider value={{ user, token, login, logout, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}

// 受保护路由组件
export function ProtectedRoute({ children, permission }: { children: React.ReactNode; permission?: string }) {
  const { user, hasPermission } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (!user) {
      navigate('/login');
    } else if (permission && !hasPermission(permission)) {
      navigate('/forbidden');
    }
  }, [user, permission, hasPermission, navigate]);

  if (!user) return null;
  if (permission && !hasPermission(permission)) return null;

  return <>{children}</>;
}
