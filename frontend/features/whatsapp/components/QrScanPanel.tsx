"use client";

import { useEffect, useRef, useState } from "react";
import { CheckCircle, Loader2, QrCode, XCircle, LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useQrSessionStream,
  type QrSessionStatus,
} from "../hooks/useQrSessionStream";

interface QrScanPanelProps {
  streamUrl: string | null;
  onPaired: (displayPhone: string, displayName: string) => void;
  onCancel: () => void;
  onRetry: () => void;
}

function CountdownRing({ durationMs = 20000 }: { durationMs?: number }) {
  const [progress, setProgress] = useState(100);
  const startRef = useRef(0);

  useEffect(() => {
    startRef.current = Date.now();
    setProgress(100); // eslint-disable-line react-hooks/set-state-in-effect -- intentional reset on mount/remount

    const interval = setInterval(() => {
      const elapsed = Date.now() - startRef.current;
      const remaining = Math.max(0, 100 - (elapsed / durationMs) * 100);
      setProgress(remaining);
    }, 100);

    return () => clearInterval(interval);
  }, [durationMs]);

  // Reset when a new QR comes in (parent remounts or key changes)
  const circumference = 2 * Math.PI * 46;
  const dashOffset = circumference - (progress / 100) * circumference;

  return (
    <svg
      className="absolute inset-0 -rotate-90"
      viewBox="0 0 100 100"
      aria-label="QR code refresh countdown"
      aria-valuenow={Math.round(progress)}
      aria-valuemin={0}
      aria-valuemax={100}
      role="progressbar"
    >
      <circle
        cx="50"
        cy="50"
        r="46"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        className="text-muted/30"
      />
      <circle
        cx="50"
        cy="50"
        r="46"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeDasharray={circumference}
        strokeDashoffset={dashOffset}
        strokeLinecap="round"
        className="text-primary transition-[stroke-dashoffset] duration-100"
      />
    </svg>
  );
}

function StatusIndicator({ status }: { status: QrSessionStatus }) {
  const config: Record<
    QrSessionStatus,
    { icon: React.ReactNode; label: string }
  > = {
    idle: { icon: <Loader2 className="size-4 animate-spin" />, label: "Initializing..." },
    awaiting_scan: {
      icon: <QrCode className="size-4" />,
      label: "Scan the QR code with your phone",
    },
    pairing: {
      icon: <Loader2 className="size-4 animate-spin" />,
      label: "Pairing...",
    },
    connected: {
      icon: <CheckCircle className="size-4 text-green-600" />,
      label: "Connected",
    },
    logged_out: {
      icon: <LogOut className="size-4 text-amber-600" />,
      label: "Device removed",
    },
    error: {
      icon: <XCircle className="size-4 text-destructive" />,
      label: "Connection error",
    },
  };

  const { icon, label } = config[status];

  return (
    <div className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
      {icon}
      <span>{label}</span>
    </div>
  );
}

export function QrScanPanel({
  streamUrl,
  onPaired,
  onCancel,
  onRetry,
}: QrScanPanelProps) {
  const {
    status,
    qrData,
    displayPhone,
    displayName,
    errorMessage,
  } = useQrSessionStream(streamUrl);
  const pairedHandled = useRef(false);

  // Use qrData itself as the countdown key — each new QR string resets the countdown
  const qrKey = qrData ?? "";

  // Notify parent on pair
  useEffect(() => {
    if (status === "connected" && displayPhone && displayName && !pairedHandled.current) {
      pairedHandled.current = true;
      onPaired(displayPhone, displayName);
    }
  }, [status, displayPhone, displayName, onPaired]);

  // Success state
  if (status === "connected") {
    return (
      <div className="flex flex-col items-center gap-4 py-8">
        <div className="flex size-16 items-center justify-center rounded-full bg-green-100 text-green-600 dark:bg-green-900/30">
          <CheckCircle className="size-8" />
        </div>
        <p className="text-sm font-medium">
          Connected as {displayName}
        </p>
      </div>
    );
  }

  // Logged out state
  if (status === "logged_out") {
    return (
      <div className="flex flex-col items-center gap-4 py-8">
        <div className="flex size-16 items-center justify-center rounded-full bg-amber-100 text-amber-600 dark:bg-amber-900/30">
          <LogOut className="size-8" />
        </div>
        <div className="space-y-1 text-center">
          <p className="text-sm font-medium">Device Removed</p>
          <p className="text-sm text-muted-foreground">
            The linked device was removed from your phone. You&apos;ll need to scan again to reconnect.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={onRetry}>
          Try again
        </Button>
      </div>
    );
  }

  // Error state
  if (status === "error") {
    return (
      <div className="flex flex-col items-center gap-4 py-8">
        <div className="flex size-16 items-center justify-center rounded-full bg-destructive/10 text-destructive">
          <XCircle className="size-8" />
        </div>
        <div className="space-y-1 text-center">
          <p className="text-sm font-medium">Connection Error</p>
          <p className="text-sm text-muted-foreground">
            {errorMessage || "Something went wrong. Please try again."}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={onRetry}>
          Try again
        </Button>
      </div>
    );
  }

  // QR display / awaiting scan
  return (
    <div className="flex flex-col items-center gap-4">
      <div className="relative flex size-[280px] items-center justify-center">
        {qrData ? (
          <>
            <div key={qrKey} className="absolute inset-0">
              <CountdownRing durationMs={20000} />
            </div>
            <div className="relative z-10 flex size-[256px] items-center justify-center rounded-lg bg-white p-2">
              {/* QR code rendered via qrcode.react — placeholder uses a simple text representation */}
              <QrCodeImage data={qrData} />
            </div>
          </>
        ) : (
          <Skeleton className="size-[256px] rounded-lg" />
        )}
      </div>

      <p className="text-xs text-muted-foreground">
        Refreshes every 20 seconds
      </p>

      <StatusIndicator status={status} />

      <Button variant="outline" size="sm" onClick={onCancel}>
        Cancel
      </Button>
    </div>
  );
}

/**
 * QR code image component using qrcode.react.
 */
function QrCodeImage({ data }: { data: string }) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [QRCodeSVG, setQRCodeSVG] = useState<React.ComponentType<any> | null>(null);

  useEffect(() => {
    import("qrcode.react").then((mod) => {
      setQRCodeSVG(() => mod.QRCodeSVG);
    });
  }, []);

  if (!QRCodeSVG) {
    return <Skeleton className="size-[240px]" />;
  }

  return (
    <div aria-label="WhatsApp QR code — scan with your phone">
      <QRCodeSVG value={data} size={240} level="M" />
    </div>
  );
}
