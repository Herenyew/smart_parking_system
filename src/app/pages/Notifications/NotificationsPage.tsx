import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, Info } from 'lucide-react';
import { api } from '@/api/client';
import { BottomNavigation } from '@/components/layout/BottomNavigation';

type BookingNotification = {
  id: string;
  title: string;
  message: string;
  read: boolean;
  createdAt: string;
};

export function NotificationsPage() {
  const navigate = useNavigate();
  const [notifications, setNotifications] = useState<BookingNotification[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    api<{ notifications: BookingNotification[] }>('/notifications', { signal: controller.signal })
      .then(({ notifications }) => {
        if (!controller.signal.aborted) setNotifications(notifications);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Unable to load notifications.');
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [refresh]);

  return (
    <div className="min-h-screen bg-[#1a1d29] pb-24">
      <header className="bg-[#2a2d39] p-6 sticky top-0 z-10">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <h1 className="text-white font-bold text-3xl">Notifications</h1>
          <button disabled={loading} onClick={() => setRefresh((value) => value + 1)} className="text-[#d97538] font-semibold hover:text-[#e98548] transition disabled:opacity-50">Refresh</button>
        </div>
        <p className="text-gray-400 text-sm">Current summaries of your actual reservations, not a notification history. Push alerts, reminders, and saved read markers are not available.</p>
      </header>
      <main className="p-4" aria-busy={loading}>
        <section className="mb-8">
          <h2 className="text-white mb-4 font-bold text-xl">Booking Updates</h2>
          {loading && <p role="status" className="text-gray-300">Loading notifications…</p>}
          {error && <p role="alert" className="text-red-400">{error} Use Refresh to retry.</p>}
          {!loading && !error && (notifications.length === 0 ? (
            <div role="status" className="bg-[#2a2d39] rounded-2xl p-8 text-center"><Bell className="w-16 h-16 text-gray-600 mx-auto mb-4" /><p className="text-gray-400">No notifications. Your bookings will appear here.</p></div>
          ) : (
            <div className="space-y-3">
              {notifications.map((notification) => (
                <article key={notification.id} className={`bg-[#2a2d39] rounded-2xl p-4 ${!notification.read ? 'border-l-4 border-[#d97538]' : ''}`}>
                  <div className="flex gap-3">
                    <div className="w-10 h-10 bg-blue-500/20 rounded-full flex items-center justify-center shrink-0"><Info className="w-5 h-5 text-blue-500" /></div>
                    <div className="flex-1 min-w-0">
                      <h3 className="text-white font-semibold mb-1">{notification.title}</h3>
                      <p className="text-gray-400 text-sm mb-2 break-words">{notification.message}</p>
                      <p className="text-gray-500 text-xs">Booking created: <time dateTime={notification.createdAt}>{new Date(notification.createdAt).toLocaleString()}</time></p>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          ))}
        </section>
        <div className="bg-[#2a2d39] rounded-2xl p-4">
          <h2 className="text-white mb-3">Quick Actions</h2>
          <button onClick={() => navigate('/sessions')} className="w-full text-left py-3 px-4 bg-[#1a1d29] rounded-xl text-gray-300 hover:bg-[#3a3d49] transition">View Parking Sessions</button>
        </div>
      </main>
      <BottomNavigation />
    </div>
  );
}
