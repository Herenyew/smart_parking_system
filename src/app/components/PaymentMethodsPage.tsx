import { useNavigate } from 'react-router-dom';
import { ArrowLeft, CreditCard, Shield } from 'lucide-react';

export function PaymentMethodsPage() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-[#1a1d29] pb-6">
      <div className="bg-[#2a2d39] p-6 flex items-center justify-between sticky top-0 z-10">
        <button onClick={() => navigate(-1)} aria-label="Go back" className="text-white">
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-white font-bold text-2xl">Payment Methods</h1>
        <div className="w-6" />
      </div>
      <div className="p-6">
        <div className="bg-[#2a2d39] rounded-2xl p-6 mb-6 text-center">
          <div className="w-20 h-20 bg-[#7a3a4a]/20 rounded-full flex items-center justify-center mx-auto mb-4">
            <CreditCard className="w-10 h-10 text-[#d97538]" />
          </div>
          <h2 className="text-white font-bold text-xl mb-3">Payments are not connected</h2>
          <p className="text-gray-400">No payment provider or wallet is connected to this app. No payment is collected, and adding payment methods or topping up a wallet is unavailable.</p>
        </div>
        <div className="bg-[#2a2d39] rounded-2xl p-4 flex items-start gap-3">
          <div className="w-10 h-10 shrink-0 bg-[#7a3a4a]/20 rounded-full flex items-center justify-center">
            <Shield className="w-5 h-5 text-[#d97538]" />
          </div>
          <div>
            <h3 className="text-white font-semibold mb-2">No card data entered or saved</h3>
            <p className="text-gray-400 text-sm">This page does not collect or save card numbers, expiry dates, security codes, or wallet details. There is no card-entry form or payment history.</p>
          </div>
        </div>
      </div>
    </div>
  );
}
