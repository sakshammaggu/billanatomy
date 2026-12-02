"use client";

import { useState } from "react";
import { Loader2 } from "lucide-react";

import { GoogleBrandMark } from "@/components/auth/GoogleBrandMark";
import { Button } from "@/components/ui/button";
import { fetchGoogleAuthUrl, getApiErrorMessage } from "@/lib/api";
import { cn } from "@/lib/utils";

interface ConnectGmailButtonProps {
  label?: string;
  disabled?: boolean;
  className?: string;
  onError?: (message: string) => void;
}

export function ConnectGmailButton({
  label = "Connect Gmail",
  disabled = false,
  className,
  onError,
}: ConnectGmailButtonProps) {
  const [isRedirecting, setIsRedirecting] = useState(false);

  const handleConnect = async () => {
    if (disabled || isRedirecting) {
      return;
    }
    setIsRedirecting(true);
    onError?.("");
    try {
      const { auth_url } = await fetchGoogleAuthUrl();
      window.location.assign(auth_url);
    } catch (err) {
      setIsRedirecting(false);
      onError?.(
        getApiErrorMessage(err, "Unable to initiate Google OAuth authorization.")
      );
    }
  };

  return (
    <Button
      type="button"
      variant="outline"
      size="lg"
      onClick={() => void handleConnect()}
      disabled={disabled || isRedirecting}
      className={cn(
        "h-10 gap-2.5 border-neutral-300 bg-white px-4 font-medium text-neutral-900 shadow-xs hover:bg-neutral-50 hover:text-neutral-950 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100 dark:hover:bg-neutral-800",
        className
      )}
    >
      {isRedirecting ? (
        <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
      ) : (
        <GoogleBrandMark className="h-4 w-4 shrink-0" />
      )}
      <span>{isRedirecting ? "Redirecting to Google…" : label}</span>
    </Button>
  );
}
