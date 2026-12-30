interface ErrorStateProps {
  title?: string;
  message: string;
  description?: string;
  retryLabel?: string;
  onRetry: () => void;
}

export function ErrorState({
  title = 'Unable to connect',
  message,
  description = 'We could not load your account or app configuration. You have not been signed out.',
  retryLabel = 'Retry connection',
  onRetry,
}: ErrorStateProps) {
  return (
    <main className="min-h-screen bg-[#1a1d29] text-white p-8 flex flex-col items-center justify-center gap-4">
      <h1 className="text-2xl font-bold">{title}</h1>
      <p role="alert">{message}</p>
      <p className="text-gray-300">{description}</p>
      <button onClick={onRetry} className="bg-[#7a3a4a] rounded-xl px-6 py-3">
        {retryLabel}
      </button>
    </main>
  );
}
