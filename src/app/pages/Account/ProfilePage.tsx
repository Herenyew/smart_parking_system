import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { User as UserIcon, ArrowLeft, Edit, CreditCard, History, Settings, ChevronRight } from 'lucide-react';
import { api } from '@/api/client';
import { BottomNavigation } from '@/components/layout/BottomNavigation';
import type { User } from '@/models/user.model';


type ProfileDraft = Pick<User, 'fullName' | 'phone' | 'vehiclePlate'>;

const menuItems = [
  { icon: History, label: 'Parking Sessions', path: '/sessions' },
  { icon: CreditCard, label: 'Payment Methods', path: '/payment-methods' },
  { icon: CreditCard, label: 'Access Permit', path: '/access-permit' },
  { icon: Settings, label: 'Settings', path: '/settings' },
];

export function ProfilePage({ onLogout }: { onLogout: () => Promise<void> }) {
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>(null);
  const [draft, setDraft] = useState<ProfileDraft>({ fullName: '', phone: '', vehiclePlate: '' });
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saved, setSaved] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setLoadError('');
    api<{ user: User }>('/profile', { signal: controller.signal })
      .then(({ user: profile }) => {
        if (!controller.signal.aborted) setUser(profile);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setLoadError(error instanceof Error ? error.message : 'Unable to load your profile.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [loadAttempt]);

  function startEditing() {
    if (!user) return;
    setDraft({ fullName: user.fullName, phone: user.phone, vehiclePlate: user.vehiclePlate });
    setSaveError('');
    setSaved(false);
    setEditing(true);
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving || loggingOut) return;
    setSaveError('');
    setSaved(false);
    const changes = {
      fullName: draft.fullName.trim(),
      phone: draft.phone.trim(),
      vehiclePlate: draft.vehiclePlate.trim(),
    };
    if (Object.values(changes).some((value) => !value)) {
      setSaveError('Full name, phone and vehicle plate are required.');
      return;
    }
    setSaving(true);
    try {
      const { user: profile } = await api<{ user: User }>('/profile', {
        method: 'PATCH',
        body: JSON.stringify(changes),
      });
      setUser(profile);
      setEditing(false);
      setSaved(true);
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : 'Unable to save your profile.');
    } finally {
      setSaving(false);
    }
  }

  async function logout() {
    if (loggingOut || saving) return;
    setLoggingOut(true);
    setLogoutError('');
    try {
      await onLogout();
    } catch (error) {
      setLogoutError(error instanceof Error ? error.message : 'Unable to log out. Please try again.');
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#1a1d29] pb-24">
      <div className="bg-[#2a2d39] p-6">
        <div className="flex items-center justify-between mb-6">
          <button onClick={() => navigate(-1)} aria-label="Go back" className="text-white">
            <ArrowLeft className="w-6 h-6" />
          </button>
          <h1 className="text-white font-bold text-2xl">Profile</h1>
          <button onClick={startEditing} disabled={!user || editing || loggingOut} aria-label="Edit profile" className="text-[#d97538] disabled:opacity-40">
            <Edit className="w-6 h-6" />
          </button>
        </div>
        <div className="text-center">
          <div className="w-24 h-24 bg-gradient-to-br from-[#7a3a4a] to-[#d97538] rounded-full flex items-center justify-center mx-auto mb-4">
            <UserIcon className="w-12 h-12 text-white" />
          </div>
          {user && <>
            <h2 className="text-white mb-1 font-bold text-2xl break-words">{user.fullName}</h2>
            <p className="text-gray-400 text-lg">{user.userType === 'staff' ? 'Staff ID' : 'Student ID'}: {user.studentId}</p>
          </>}
        </div>
      </div>

      <div className="p-4">
        {loading && <p role="status" className="text-gray-400 mb-6">Loading your profile…</p>}
        {loadError && <div role="alert" className="bg-red-600/10 text-red-300 rounded-xl p-4 mb-6">
          <p>{loadError}</p>
          <button onClick={() => setLoadAttempt((attempt) => attempt + 1)} className="mt-3 underline">Retry loading profile</button>
        </div>}
        {saved && <p role="status" className="text-green-400 mb-4">Profile saved.</p>}

        {user && (editing ? (
          <form onSubmit={saveProfile} className="bg-[#2a2d39] rounded-2xl p-4 mb-6" aria-busy={saving}>
            <h3 className="text-white mb-4 font-semibold">Edit Profile</h3>
            <fieldset disabled={saving || loggingOut} className="space-y-4">
              {([
                { key: 'fullName', label: 'Full name', autoComplete: 'name', maxLength: 200, type: 'text' },
                { key: 'phone', label: 'Phone', autoComplete: 'tel', maxLength: 50, type: 'tel' },
                { key: 'vehiclePlate', label: 'Vehicle plate', autoComplete: 'off', maxLength: 50, type: 'text' },
              ] as const).map((field) => (
                <div key={field.key}>
                  <label htmlFor={`profile-${field.key}`} className="block text-gray-400 mb-2">{field.label}</label>
                  <input id={`profile-${field.key}`} name={field.key} type={field.type} autoComplete={field.autoComplete} required maxLength={field.maxLength}
                    value={draft[field.key]} onChange={(event) => setDraft({ ...draft, [field.key]: event.target.value })}
                    className="w-full bg-[#1a1d29] text-white px-4 py-3 rounded-xl outline-none focus:ring-2 focus:ring-[#d97538] disabled:opacity-50" />
                </div>
              ))}
              <p className="text-gray-400 text-sm">Email and account identity fields cannot be changed here.</p>
              {saveError && <p role="alert" className="text-red-300">{saveError}</p>}
              <div className="flex gap-3">
                <button type="button" onClick={() => { setEditing(false); setSaveError(''); }} className="flex-1 bg-[#1a1d29] text-white py-3 rounded-xl disabled:opacity-50">Cancel</button>
                <button type="submit" className="flex-1 bg-[#7a3a4a] text-white py-3 rounded-xl disabled:opacity-50">{saving ? 'Saving…' : 'Save Profile'}</button>
              </div>
            </fieldset>
          </form>
        ) : (
          <div className="bg-[#2a2d39] rounded-2xl p-4 mb-6">
            <h3 className="text-white mb-4 font-semibold">Profile Information</h3>
            <dl className="space-y-4">
              {[
                ['Full name', user.fullName], ['Email', user.email],
                [user.userType === 'staff' ? 'Staff ID' : 'Student ID', user.studentId],
                ['Phone', user.phone], ['Vehicle plate', user.vehiclePlate],
                ['Account type', user.userType], ['Gender', user.gender],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-gray-400 text-sm">{label}</dt>
                  <dd className="text-white break-words">{value || 'Not provided'}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}

        <div className="bg-[#2a2d39] rounded-2xl overflow-hidden mb-6">
          {menuItems.map(({ icon: Icon, label, path }, index) => (
            <Link key={path} to={path} className={`flex items-center gap-3 p-4 hover:bg-[#3a3d49] transition ${index !== menuItems.length - 1 ? 'border-b border-gray-700' : ''}`}>
              <div className="w-10 h-10 bg-[#7a3a4a]/20 rounded-full flex items-center justify-center">
                <Icon className="w-5 h-5 text-[#d97538]" />
              </div>
              <span className="flex-1 text-white">{label}</span>
              <ChevronRight className="w-5 h-5 text-gray-400" />
            </Link>
          ))}
        </div>
        {logoutError && <p role="alert" className="text-red-300 mb-3">{logoutError}</p>}
        <button onClick={logout} disabled={loggingOut || saving} className="w-full bg-red-600/20 text-red-400 py-4 rounded-xl hover:bg-red-600/30 transition font-semibold text-lg text-center disabled:opacity-50">
          {loggingOut ? 'Logging out…' : 'Logout'}
        </button>
      </div>
      <BottomNavigation />
    </div>
  );
}
