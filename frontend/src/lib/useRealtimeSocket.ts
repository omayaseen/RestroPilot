import { useEffect, useRef, useState } from "react";
import { getAccessToken } from "@/lib/authStorage";
import { env } from "@/lib/env";

export type SocketConnectionState = "idle" | "connecting" | "connected" | "disconnected";

export interface RealtimeMessage {
  event: string;
  timestamp?: string;
  order_id?: string;
  order_number?: string;
  status?: string;
  payment_status?: string;
  version?: number;
  order?: unknown;
  [key: string]: unknown;
}

function buildWsUrl(path: string, token: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const base = env.apiBaseUrl;
  const fullHttpPath = base.startsWith("http")
    ? `${base}${normalizedPath}`
    : `${window.location.origin}${base}${normalizedPath}`;
  const wsUrl = fullHttpPath.replace(/^http/i, "ws");
  const separator = wsUrl.includes("?") ? "&" : "?";
  return `${wsUrl}${separator}token=${encodeURIComponent(token)}`;
}

export function useRealtimeSocket(
  path: string | null,
  options: {
    enabled?: boolean;
    onEvent?: (msg: RealtimeMessage) => void;
    onReconnect?: () => void;
  },
): SocketConnectionState {
  const { enabled = true, onEvent, onReconnect } = options;
  const [state, setState] = useState<SocketConnectionState>("idle");
  const onEventRef = useRef(onEvent);
  const onReconnectRef = useRef(onReconnect);
  onEventRef.current = onEvent;
  onReconnectRef.current = onReconnect;

  useEffect(() => {
    if (!enabled || !path) {
      setState("idle");
      return;
    }

    let closed = false;
    let socket: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let hasConnectedOnce = false;
    let retryCount = 0;

    const connect = () => {
      const token = getAccessToken();
      if (!token || closed) {
        setState("disconnected");
        return;
      }

      setState("connecting");
      try {
        socket = new WebSocket(buildWsUrl(path, token));
      } catch {
        setState("disconnected");
        return;
      }

      socket.onopen = () => {
        if (closed) {
          socket?.close();
          return;
        }
        setState("connected");
        retryCount = 0;
        if (hasConnectedOnce) {
          onReconnectRef.current?.();
        }
        hasConnectedOnce = true;

        pingTimer = window.setInterval(() => {
          if (socket?.readyState === WebSocket.OPEN) {
            socket.send("ping");
          }
        }, 25_000);
      };

      socket.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(String(evt.data)) as RealtimeMessage;
          if (parsed.event && parsed.event !== "pong") {
            onEventRef.current?.(parsed);
          }
        } catch {
          // Ignore malformed payloads
        }
      };

      socket.onclose = (evt) => {
        if (pingTimer !== null) {
          window.clearInterval(pingTimer);
          pingTimer = null;
        }
        if (closed) return;
        setState("disconnected");
        // Do not aggressively retry auth/permission rejections.
        if (evt.code === 4401 || evt.code === 4403) {
          return;
        }
        const delay = Math.min(15_000, 1_500 * Math.pow(1.6, retryCount));
        retryCount += 1;
        reconnectTimer = window.setTimeout(connect, delay);
      };

      socket.onerror = () => {
        socket?.close();
      };
    };

    connect();

    return () => {
      closed = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (pingTimer !== null) window.clearInterval(pingTimer);
      socket?.close();
    };
  }, [path, enabled]);

  return state;
}
