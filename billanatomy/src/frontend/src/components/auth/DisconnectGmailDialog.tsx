"use client";

import { useState } from "react";
import { Loader2, Unplug } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { disconnectGmail, getApiErrorMessage } from "@/lib/api";

interface DisconnectGmailDialogProps {
  email: string | null;
  onDisconnected?: (message: string) => Promise<void> | void;
  onError?: (message: string) => void;
}

export function DisconnectGmailDialog({
  email,
  onDisconnected,
  onError,
}: DisconnectGmailDialogProps) {
  const [open, setOpen] = useState(false);
  const [isDisconnecting, setIsDisconnecting] = useState(false);

  const handleConfirm = async () => {
    if (isDisconnecting) {
      return;
    }
    setIsDisconnecting(true);
    onError?.("");
    try {
      const result = await disconnectGmail();
      setOpen(false);
      await onDisconnected?.(result.message);
    } catch (err) {
      onError?.(
        getApiErrorMessage(err, "Failed to disconnect Gmail account.")
      );
    } finally {
      setIsDisconnecting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="gap-1.5 border-red-200 text-red-700 hover:bg-red-50 hover:text-red-800 dark:border-red-900 dark:text-red-300 dark:hover:bg-red-950/50"
        >
          <Unplug className="h-3.5 w-3.5" />
          <span>Disconnect</span>
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Disconnect Gmail account?</DialogTitle>
          <DialogDescription>
            {email ? (
              <>
                This will revoke BillAnatomy&apos;s read-only access for{" "}
                <span className="font-medium text-foreground">{email}</span>,
                delete encrypted OAuth tokens from MongoDB, and reset your Gmail
                sync watermark. Previously parsed bills stay in your database.
              </>
            ) : (
              <>
                This will revoke stored Gmail OAuth tokens and reset your Gmail
                sync watermark. Previously parsed bills stay in your database.
              </>
            )}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={() => setOpen(false)}
            disabled={isDisconnecting}
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="destructive"
            onClick={() => void handleConfirm()}
            disabled={isDisconnecting}
            className="gap-1.5"
          >
            {isDisconnecting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            <span>{isDisconnecting ? "Disconnecting…" : "Disconnect Gmail"}</span>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
