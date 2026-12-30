import { useNavigate } from 'react-router-dom';
import { useInventoryDescription, useRuntimeConfig } from '@/config/runtimeConfig';
import { MANAGED_ACCOUNTS_NOTICE } from '@/constants/parking.constants';
import { ArrowLeft, Bell, Moon, Globe, Shield } from 'lucide-react';

const settingsSections = [
  {
    title: 'Appearance & Language',
    items: [
      { icon: Moon, label: 'Dark theme', description: 'The app uses a dark theme. Theme switching is not available.' },
      { icon: Globe, label: 'English', description: 'The app is available in English. Other languages are not configured.' },
    ],
  },
  {
    title: 'Booking Updates',
    items: [
      { icon: Bell, label: 'In-app updates only', description: 'Booking updates are available inside the app for your actual reservations.' },
      { icon: Bell, label: 'Email & push notifications', description: 'Email and push notifications are not configured. No external reminders or availability alerts are sent.' },
    ],
  },
  {
    title: 'Account Access',
    items: [
      { icon: Shield, label: 'Single sign-on', description: 'University SSO is not configured. Sign in using your registered app account.' },
    ],
  },
];

export function SettingsPage() {
  const navigate = useNavigate();
  const { registrationEnabled } = useRuntimeConfig();
  const inventoryDescription = useInventoryDescription();

  return (
    <div className="min-h-screen bg-[#1a1d29] pb-6">
      <div className="bg-[#2a2d39] p-6 flex items-center justify-between sticky top-0 z-10">
        <button onClick={() => navigate(-1)} aria-label="Go back" className="text-white">
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-white font-bold text-2xl">Settings</h1>
        <div className="w-6" />
      </div>
      <div className="p-4 space-y-6">
        <p className="text-gray-400 text-sm px-2">Current app configuration. These settings are informational and cannot be changed here.</p>
        <section className="bg-[#2a2d39] rounded-2xl p-4 space-y-3">
          <h2 className="text-white">Parking inventory & accounts</h2>
          <p className="text-gray-400 text-sm">{inventoryDescription}</p>
          <p className="text-gray-400 text-sm">{registrationEnabled ? 'Public registration is available.' : MANAGED_ACCOUNTS_NOTICE}</p>
          <p className="text-gray-400 text-sm">Payments are not enabled. No payments are collected in this app.</p>
        </section>
        {settingsSections.map((section) => (
          <section key={section.title}>
            <h2 className="text-gray-400 text-sm mb-3 px-2">{section.title}</h2>
            <div className="bg-[#2a2d39] rounded-2xl overflow-hidden">
              {section.items.map(({ icon: Icon, label, description }, index) => (
                <div key={label} className={`p-4 flex items-start gap-3 ${index !== section.items.length - 1 ? 'border-b border-gray-700' : ''}`}>
                  <div className="w-10 h-10 shrink-0 bg-[#7a3a4a]/20 rounded-full flex items-center justify-center">
                    <Icon className="w-5 h-5 text-[#d97538]" />
                  </div>
                  <div>
                    <h3 className="text-white">{label}</h3>
                    <p className="text-gray-400 text-sm mt-1">{description}</p>
                  </div>
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
