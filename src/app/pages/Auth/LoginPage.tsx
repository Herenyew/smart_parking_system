import { useRef, useState } from 'react';
import { api } from '@/api/client';
import { useRuntimeConfig } from '@/config/runtimeConfig';
import { MANAGED_ACCOUNTS_NOTICE } from '@/constants/parking.constants';
import type { User } from '@/models/user.model';
import { useNavigate } from 'react-router-dom';
import { Mail, AlertCircle } from 'lucide-react';

interface LoginPageProps {
  onLogin: (user: User) => void;
  notice?: string;
}

export function LoginPage({ onLogin, notice }: LoginPageProps) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const navigate = useNavigate();
  const { registrationEnabled } = useRuntimeConfig();

  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const handleLogin = async () => {
    if (submitting.current) return;
    // Validation
    if (!email.trim()) {
      setError('Please enter your email');
      return;
    }
    if (!password.trim()) {
      setError('Please enter your password');
      return;
    }

    setError('');
    submitting.current = true;
    setPending(true);
    try {
      const { user } = await api<{ user: User }>('/auth/login', {
        method: 'POST', body: JSON.stringify({ email, password }),
      });
      onLogin(user);
      navigate('/parking-map');
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Unable to sign in.');
    } finally {
      submitting.current = false;
      setPending(false);
    }
  };


  const handleRegister = () => {
    navigate('/register');
  };

  return (
    <div className="min-h-screen bg-[#1a1d29] flex items-center justify-center p-6">
      <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <h1 className="text-white mb-2 font-bold text-3xl">Welcome Back</h1>
          <p className="text-gray-400 text-lg">Sign in to continue parking</p>
        </div>

        {notice && <p role="status" className="mb-4 text-yellow-400">{notice}</p>}
        {/* Error Message */}
        {error && (
          <div role="alert" className="mb-4 bg-red-500/10 border border-red-500 text-red-500 px-4 py-3 rounded-xl flex items-center gap-3">
            <AlertCircle className="w-5 h-5 flex-shrink-0" />
            <p className="text-sm">{error}</p>
          </div>
        )}

        {/* Login Form */}
        <div className="space-y-4 mb-6">
          <div>
            <label htmlFor="login-email" className="text-gray-400 mb-2 block font-semibold">Email</label>
            <input
              id="login-email"
              autoComplete="username"
              type="email"
              placeholder="Enter your email"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                setError('');
              }}
              className="w-full bg-[#2a2d39] text-white px-4 py-4 rounded-xl outline-none focus:ring-2 focus:ring-[#7a3a4a] text-lg"
            />
          </div>
          <div>
            <label htmlFor="login-password" className="text-gray-400 mb-2 block font-semibold">Password</label>
            <input
              id="login-password"
              autoComplete="current-password"
              type="password"
              placeholder="Enter your password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                setError('');
              }}
              onKeyPress={(e) => {
                if (e.key === 'Enter') {
                  handleLogin();
                }
              }}
              className="w-full bg-[#2a2d39] text-white px-4 py-4 rounded-xl outline-none focus:ring-2 focus:ring-[#7a3a4a] text-lg"
            />
          </div>
        </div>

        {/* Forgot Password */}
        <div className="text-right mb-6">
          <button onClick={() => setError('Password recovery is unavailable in this app. Please contact your parking operator for help accessing your account.')} className="text-[#d97538] hover:underline text-center font-medium">
            Forgot Password?
          </button>
        </div>

        {/* Login Button */}
        <button
          onClick={handleLogin}
          disabled={pending}
          className="w-full bg-[#7a3a4a] text-white py-4 rounded-xl hover:bg-[#8a4a5a] transition mb-6 font-semibold text-lg text-center"
        >
          {pending ? 'Signing in…' : 'Sign In'}
        </button>

        {/* Divider */}
        <div className="flex items-center gap-4 mb-6">
          <div className="flex-1 h-px bg-gray-600"></div>
          <span className="text-gray-400 font-medium">OR</span>
          <div className="flex-1 h-px bg-gray-600"></div>
        </div>

        {/* Alternative Login */}
        <button
          disabled
          aria-describedby="google-sign-in-unavailable"
          className="w-full bg-[#2a2d39] text-white py-4 rounded-xl hover:bg-[#3a3d49] transition mb-4 flex items-center justify-center gap-3 font-semibold text-lg"
        >
          <Mail className="w-5 h-5" />
          Sign in with Google (unavailable)
        </button>

        <p id="google-sign-in-unavailable" className="text-gray-400 text-sm mb-4">Google sign-in is not configured. Use your app email and password.</p>

        {/* Register Link */}
        {registrationEnabled ? <p className="text-center text-gray-400 text-lg">
          Don't have an account?{' '}
          <button
            onClick={handleRegister}
            className="text-[#d97538] hover:underline font-semibold"
          >
            Register
          </button>
        </p> : <p className="text-gray-400 text-lg">{MANAGED_ACCOUNTS_NOTICE}</p>}
      </div>
    </div>
  );
}
