import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, CreditCard, History } from 'lucide-react';

export function AccessPermitPage() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-[#1a1d29] pb-6">
      <div className="bg-[#2a2d39] p-6 flex items-center justify-between sticky top-0 z-10">
        <button onClick={() => navigate(-1)} aria-label="Go back" className="text-white">
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-white font-bold text-2xl">Access Permit</h1>
        <div className="w-6" />
      </div>
      <div className="p-6">
        <div className="bg-[#2a2d39] rounded-2xl p-6 mb-6 text-center">
          <div className="w-20 h-20 bg-[#7a3a4a]/20 rounded-full flex items-center justify-center mx-auto mb-4">
            <CreditCard className="w-10 h-10 text-[#d97538]" />
          </div>
          <h2 className="text-white font-bold text-xl mb-3">No permit issued</h2>
          <p className="text-gray-400">Access permits are unavailable in this app. No permit has been issued, and there is no QR code or gate-access credential to present.</p>
        </div>
        <div className="bg-[#2a2d39] rounded-2xl p-4 mb-6">
          <h3 className="text-white font-semibold mb-2">Your actual reservations</h3>
          <p className="text-gray-400 text-sm">Use Parking Sessions to view your actual reservations and their current status. A reservation is not an access permit.</p>
        </div>
        <Link to="/sessions" className="w-full bg-[#7a3a4a] text-white py-4 rounded-xl hover:bg-[#8a4a5a] transition flex items-center justify-center gap-2 font-semibold">
          <History className="w-5 h-5" />
          View Parking Sessions
        </Link>
      </div>
    </div>
  );
}
