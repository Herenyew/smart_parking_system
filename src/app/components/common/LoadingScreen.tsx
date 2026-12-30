interface LoadingScreenProps {
  message?: string;
}

export function LoadingScreen({
  message = 'Loading your account and app configuration…',
}: LoadingScreenProps) {
  return (
    <div className="min-h-screen bg-[#1a1d29] text-white p-8" role="status">
      {message}
    </div>
  );
}
