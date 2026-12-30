import { useState } from 'react';
import { useInventoryDescription, useRuntimeConfig } from '@/config/runtimeConfig';
import { ChevronRight, MapPin, Calendar, Clock } from 'lucide-react';
import carImage from '../../../../assets/a854c88f61107d88a008dfea8db29cf5d402c789.png';

export function WelcomePage({ onComplete }: { onComplete: () => void }) {
  const [currentSlide, setCurrentSlide] = useState(0);
  const { environment, inventoryMode } = useRuntimeConfig();
  const inventoryDescription = useInventoryDescription();
  const demo = environment === 'development' && inventoryMode === 'simulated';

  const slides = [
    {
      title: demo ? 'Welcome to Sharjah Smart Parking' : 'Welcome to Smart Parking',
      description: 'Find, reserve, and manage your parking spot',
      image: carImage,
      icon: MapPin,
    },
    {
      title: 'Parking Availability',
      description: inventoryDescription,
      icon: MapPin,
    },
    {
      title: 'Easy Reservations',
      description: 'Reserve your spot in advance and save time',
      icon: Calendar,
    },
    {
      title: 'Track Your Sessions',
      description: 'Monitor your reservations and parking sessions. No payments are collected in this app.',
      icon: Clock,
    },
  ];

  const handleNext = () => {
    if (currentSlide < slides.length - 1) {
      setCurrentSlide(currentSlide + 1);
    } else {
      onComplete();
    }
  };

  const handleSkip = () => {
    onComplete();
  };

  const currentSlideData = slides[currentSlide];
  const Icon = currentSlideData.icon;

  return (
    <div className="min-h-screen bg-[#1a1d29] flex flex-col items-center justify-between p-6">
      {/* Skip Button */}
      <div className="w-full flex justify-end">
        <button
          onClick={handleSkip}
          className="text-gray-400 hover:text-white transition text-center"
        >
          Skip
        </button>
      </div>

      {/* Content */}
      <div className="flex-1 flex flex-col items-center justify-center text-center">
        {/* Icon or Image */}
        {currentSlide === 0 ? (
          <div className="mb-8">
            <img
              src={carImage}
              alt="Parking"
              className="w-80 h-80 object-contain"
            />
          </div>
        ) : (
          <div className="w-32 h-32 bg-gradient-to-br from-[#7a3a4a] to-[#d97538] rounded-full flex items-center justify-center mb-8">
            <Icon className="w-16 h-16 text-white" />
          </div>
        )}

        {/* Title */}
        <h1 className="text-white mb-4 max-w-md font-bold text-3xl">
          {currentSlideData.title}
        </h1>

        {/* Description */}
        <p className="text-gray-400 max-w-sm text-lg">
          {currentSlideData.description}
        </p>
      </div>

      {/* Bottom Section */}
      <div className="w-full">
        {/* Dots Indicator */}
        <div className="flex justify-center gap-2 mb-8">
          {slides.map((_, index) => (
            <div
              key={index}
              className={`h-2 rounded-full transition-all ${index === currentSlide
                ? 'w-8 bg-[#d97538]'
                : 'w-2 bg-gray-600'
                }`}
            />
          ))}
        </div>

        {/* Next Button */}
        <button
          onClick={handleNext}
          className="w-full bg-[#7a3a4a] text-white py-4 rounded-xl hover:bg-[#8a4a5a] transition flex items-center justify-center gap-2 font-semibold text-lg"
        >
          {currentSlide === slides.length - 1 ? 'Get Started' : 'Next'}
          <ChevronRight className="w-5 h-5" />
        </button>
      </div>
    </div>
  );
}
