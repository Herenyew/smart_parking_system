import { useRef, useState } from 'react';
import { api, ApiError } from '@/api/client';
import { useRuntimeConfig } from '@/config/runtimeConfig';
import { MANAGED_ACCOUNTS_NOTICE } from '@/constants/parking.constants';
import type { User as AccountUser } from '@/models/user.model';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, AlertCircle, CheckCircle2, User, Mail, Lock, IdCard, Phone, Car } from 'lucide-react';

interface RegisterPageProps {
  onLogin: (user: AccountUser) => void;
}

export function RegisterPage({ onLogin }: RegisterPageProps) {
  const navigate = useNavigate();
  const { registrationEnabled } = useRuntimeConfig();
  const [formData, setFormData] = useState({
    fullName: '',
    studentId: '',
    email: '',
    phone: '',
    password: '',
    confirmPassword: '',
    vehiclePlate: '',
    userType: 'student' as 'student' | 'staff',
    gender: 'male' as 'male' | 'female',
  });
  const [errors, setErrors] = useState<{ [key: string]: string }>({});
  const [showSuccess, setShowSuccess] = useState(false);

  const validateForm = () => {
    const newErrors: { [key: string]: string } = {};

    if (!formData.fullName.trim()) {
      newErrors.fullName = 'Full name is required';
    }

    if (!formData.studentId.trim()) {
      newErrors.studentId = 'Student/Staff ID is required';
    }

    if (!formData.email.trim()) {
      newErrors.email = 'Email is required';
    } else if (!formData.email.trim().toLowerCase().endsWith('@uaeu.ac.ae')) {
      newErrors.email = 'Please use your UAEU email (@uaeu.ac.ae)';
    }

    if (!formData.phone.trim()) {
      newErrors.phone = 'Phone number is required';
    }

    if (!formData.password.trim()) {
      newErrors.password = 'Password is required';
    } else if (formData.password.length < 8) {
      newErrors.password = 'Password must be at least 8 characters';
    }

    if (!formData.confirmPassword.trim()) {
      newErrors.confirmPassword = 'Please confirm your password';
    } else if (formData.password !== formData.confirmPassword) {
      newErrors.confirmPassword = 'Passwords do not match';
    }

    if (!formData.vehiclePlate.trim()) {
      newErrors.vehiclePlate = 'Vehicle plate number is required';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const handleRegister = async () => {
    if (!registrationEnabled || submitting.current || !validateForm()) return;
    submitting.current = true;
    setPending(true);
    try {
      const { confirmPassword, ...registration } = formData;
      const { user } = await api<{ user: AccountUser }>('/auth/register', {
        method: 'POST', body: JSON.stringify(registration),
      });
      setShowSuccess(true);
      onLogin(user);
      navigate('/parking-map');
    } catch (error) {
      setErrors({
        submit: error instanceof ApiError && error.status === 403
          ? 'Public registration is closed. Please email your parking operator to request an account, then sign in with the credentials they provide.'
          : error instanceof Error ? error.message : 'Unable to create account.'
      });
    } finally {
      submitting.current = false;
      setPending(false);
    }
  };

  const handleInputChange = (field: string, value: string) => {
    setFormData({ ...formData, [field]: value });
    // Clear error for this field when user starts typing
    if (errors[field]) {
      setErrors({ ...errors, [field]: '' });
    }
  };

  if (!registrationEnabled) return (
    <main className="min-h-screen bg-[#1a1d29] p-6 flex items-center justify-center">
      <section className="w-full max-w-md space-y-6">
        <h1 className="text-white font-bold text-3xl">Operator-managed accounts</h1>
        <p className="text-gray-300 text-lg">{MANAGED_ACCOUNTS_NOTICE}</p>
        <button onClick={() => navigate('/login')} className="w-full bg-[#7a3a4a] text-white py-4 rounded-xl">Back to sign in</button>
      </section>
    </main>
  );

  return (
    <div className="min-h-screen bg-[#1a1d29] p-6">
      {/* Success Notification */}
      {showSuccess && (
        <div className="fixed top-6 left-1/2 -translate-x-1/2 bg-green-500 text-white px-6 py-4 rounded-2xl shadow-lg z-50 flex items-center gap-3 animate-slideDown">
          <CheckCircle2 className="w-6 h-6" />
          <div>
            <p className="font-semibold text-lg">Registration Successful!</p>
            <p className="text-sm text-green-100">Redirecting to parking map...</p>
          </div>
        </div>
      )}

      <div className="max-w-md mx-auto">
        {/* Header */}
        <div className="flex items-center mb-8">
          <button
            onClick={() => navigate('/login')}
            aria-label="Back to sign in"
            className="text-white"
          >
            <ArrowLeft className="w-6 h-6" />
          </button>
          <h1 className="text-white font-bold text-3xl ml-4">Create Account</h1>
        </div>

        <p className="text-gray-400 text-lg mb-6">Join UAEU Smart Parking</p>

        {errors.submit && <p role="alert" className="text-red-400 mb-4">{errors.submit}</p>}
        <div className="space-y-4">
          {/* User Type Selection */}
          <div>
            <label className="text-gray-400 mb-2 block font-semibold">Account Type</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                onClick={() => handleInputChange('userType', 'student')}
                className={`py-3 rounded-xl transition font-semibold text-center ${formData.userType === 'student'
                  ? 'bg-[#7a3a4a] text-white'
                  : 'bg-[#2a2d39] text-gray-400'
                  }`}
              >
                Student
              </button>
              <button
                onClick={() => handleInputChange('userType', 'staff')}
                className={`py-3 rounded-xl transition font-semibold text-center ${formData.userType === 'staff'
                  ? 'bg-[#7a3a4a] text-white'
                  : 'bg-[#2a2d39] text-gray-400'
                  }`}
              >
                Staff
              </button>
            </div>
          </div>

          {/* Gender Selection */}
          <div>
            <label className="text-gray-400 mb-2 block font-semibold">Gender</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                onClick={() => handleInputChange('gender', 'male')}
                className={`py-3 rounded-xl transition font-semibold text-center ${formData.gender === 'male'
                  ? 'bg-[#7a3a4a] text-white'
                  : 'bg-[#2a2d39] text-gray-400'
                  }`}
              >
                Male
              </button>
              <button
                onClick={() => handleInputChange('gender', 'female')}
                className={`py-3 rounded-xl transition font-semibold text-center ${formData.gender === 'female'
                  ? 'bg-[#7a3a4a] text-white'
                  : 'bg-[#2a2d39] text-gray-400'
                  }`}
              >
                Female
              </button>
            </div>
          </div>

          {/* Full Name */}
          <div>
            <label htmlFor="register-name" className="text-gray-400 mb-2 block font-semibold">Full Name</label>
            <div className="relative">
              <User className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
              <input
                type="text"
                placeholder="Enter your full name"
                id="register-name" autoComplete="name"
                value={formData.fullName}
                onChange={(e) => handleInputChange('fullName', e.target.value)}
                className={`w-full bg-[#2a2d39] text-white pl-12 pr-4 py-4 rounded-xl outline-none focus:ring-2 ${errors.fullName ? 'ring-2 ring-red-500' : 'focus:ring-[#7a3a4a]'
                  } text-lg`}
              />
            </div>
            {errors.fullName && (
              <p className="text-red-500 text-sm mt-1 flex items-center gap-1">
                <AlertCircle className="w-4 h-4" />
                {errors.fullName}
              </p>
            )}
          </div>

          {/* Student/Staff ID */}
          <div>
            <label htmlFor="register-student-id" className="text-gray-400 mb-2 block font-semibold">
              {formData.userType === 'student' ? 'Student ID' : 'Staff ID'}
            </label>
            <div className="relative">
              <IdCard className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
              <input
                type="text"
                placeholder={formData.userType === 'student' ? 'e.g., 202112345' : 'e.g., S12345'}
                id="register-student-id"
                value={formData.studentId}
                onChange={(e) => handleInputChange('studentId', e.target.value)}
                className={`w-full bg-[#2a2d39] text-white pl-12 pr-4 py-4 rounded-xl outline-none focus:ring-2 ${errors.studentId ? 'ring-2 ring-red-500' : 'focus:ring-[#7a3a4a]'
                  } text-lg`}
              />
            </div>
            {errors.studentId && (
              <p className="text-red-500 text-sm mt-1 flex items-center gap-1">
                <AlertCircle className="w-4 h-4" />
                {errors.studentId}
              </p>
            )}
          </div>

          {/* Email */}
          <div>
            <label htmlFor="register-email" className="text-gray-400 mb-2 block font-semibold">University Email</label>
            <div className="relative">
              <Mail className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
              <input
                type="email"
                placeholder="your.name@uaeu.ac.ae"
                id="register-email" autoComplete="username"
                value={formData.email}
                onChange={(e) => handleInputChange('email', e.target.value)}
                className={`w-full bg-[#2a2d39] text-white pl-12 pr-4 py-4 rounded-xl outline-none focus:ring-2 ${errors.email ? 'ring-2 ring-red-500' : 'focus:ring-[#7a3a4a]'
                  } text-lg`}
              />
            </div>
            {errors.email && (
              <p className="text-red-500 text-sm mt-1 flex items-center gap-1">
                <AlertCircle className="w-4 h-4" />
                {errors.email}
              </p>
            )}
          </div>

          {/* Phone Number */}
          <div>
            <label htmlFor="register-phone" className="text-gray-400 mb-2 block font-semibold">Phone Number</label>
            <div className="relative">
              <Phone className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
              <input
                type="tel"
                placeholder="+971 50 123 4567"
                id="register-phone" autoComplete="tel"
                value={formData.phone}
                onChange={(e) => handleInputChange('phone', e.target.value)}
                className={`w-full bg-[#2a2d39] text-white pl-12 pr-4 py-4 rounded-xl outline-none focus:ring-2 ${errors.phone ? 'ring-2 ring-red-500' : 'focus:ring-[#7a3a4a]'
                  } text-lg`}
              />
            </div>
            {errors.phone && (
              <p className="text-red-500 text-sm mt-1 flex items-center gap-1">
                <AlertCircle className="w-4 h-4" />
                {errors.phone}
              </p>
            )}
          </div>

          {/* Vehicle Plate Number */}
          <div>
            <label htmlFor="register-plate" className="text-gray-400 mb-2 block font-semibold">Vehicle Plate Number</label>
            <div className="relative">
              <Car className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
              <input
                type="text"
                placeholder="e.g., ABC 1234"
                id="register-plate"
                value={formData.vehiclePlate}
                onChange={(e) => handleInputChange('vehiclePlate', e.target.value.toUpperCase())}
                className={`w-full bg-[#2a2d39] text-white pl-12 pr-4 py-4 rounded-xl outline-none focus:ring-2 ${errors.vehiclePlate ? 'ring-2 ring-red-500' : 'focus:ring-[#7a3a4a]'
                  } text-lg`}
              />
            </div>
            {errors.vehiclePlate && (
              <p className="text-red-500 text-sm mt-1 flex items-center gap-1">
                <AlertCircle className="w-4 h-4" />
                {errors.vehiclePlate}
              </p>
            )}
          </div>

          {/* Password */}
          <div>
            <label htmlFor="register-password" className="text-gray-400 mb-2 block font-semibold">Password</label>
            <div className="relative">
              <Lock className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
              <input
                type="password"
                placeholder="Create a password (min. 8 characters)"
                id="register-password" autoComplete="new-password"
                value={formData.password}
                onChange={(e) => handleInputChange('password', e.target.value)}
                className={`w-full bg-[#2a2d39] text-white pl-12 pr-4 py-4 rounded-xl outline-none focus:ring-2 ${errors.password ? 'ring-2 ring-red-500' : 'focus:ring-[#7a3a4a]'
                  } text-lg`}
              />
            </div>
            {errors.password && (
              <p className="text-red-500 text-sm mt-1 flex items-center gap-1">
                <AlertCircle className="w-4 h-4" />
                {errors.password}
              </p>
            )}
          </div>

          {/* Confirm Password */}
          <div>
            <label htmlFor="register-confirm" className="text-gray-400 mb-2 block font-semibold">Confirm Password</label>
            <div className="relative">
              <Lock className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
              <input
                type="password"
                placeholder="Re-enter your password"
                id="register-confirm" autoComplete="new-password"
                value={formData.confirmPassword}
                onChange={(e) => handleInputChange('confirmPassword', e.target.value)}
                className={`w-full bg-[#2a2d39] text-white pl-12 pr-4 py-4 rounded-xl outline-none focus:ring-2 ${errors.confirmPassword ? 'ring-2 ring-red-500' : 'focus:ring-[#7a3a4a]'
                  } text-lg`}
              />
            </div>
            {errors.confirmPassword && (
              <p className="text-red-500 text-sm mt-1 flex items-center gap-1">
                <AlertCircle className="w-4 h-4" />
                {errors.confirmPassword}
              </p>
            )}
          </div>

          {/* Register Button */}
          <button
            onClick={handleRegister}
            disabled={pending}
            className="w-full bg-[#7a3a4a] text-white py-4 rounded-xl hover:bg-[#8a4a5a] transition font-semibold text-lg text-center mt-6"
          >
            Create Account
          </button>

          {/* Login Link */}
          <p className="text-center text-gray-400 text-lg pt-4">
            Already have an account?{' '}
            <button
              onClick={() => navigate('/login')}
              className="text-[#d97538] hover:underline font-semibold"
            >
              Sign In
            </button>
          </p>
        </div>
      </div>
    </div>
  );
}
