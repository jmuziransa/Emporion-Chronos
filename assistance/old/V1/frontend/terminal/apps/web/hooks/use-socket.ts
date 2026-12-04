import { useEffect, useRef, useState, useCallback } from "react";

type MessageHandler = (data: any) => void;

const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

export function useWebSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const handlersRef = useRef<Map<string, MessageHandler[]>>(new Map());
  const [connected, setConnected] = useState(false);

  const subscribe = useCallback((channel: string, handler: MessageHandler) => {
    if (!handlersRef.current.has(channel)) {
      handlersRef.current.set(channel, []);
    }
    handlersRef.current.get(channel)!.push(handler);
    return () => {
      const handlers = handlersRef.current.get(channel);
      if (handlers) {
        const idx = handlers.indexOf(handler);
        if (idx >= 0) handlers.splice(idx, 1);
      }
    };
  }, []);

  useEffect(() => {
    function connect() {
      const ws = new WebSocket(WS_URL);
      ws.onopen = () => setConnected(true);
      ws.onclose = () => { setConnected(false); setTimeout(connect, 3000); };
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          const handlers = handlersRef.current.get(msg.channel);
          if (handlers) handlers.forEach(h => h(msg.data));
        } catch {}
      };
      wsRef.current = ws;
    }
    connect();
    return () => { wsRef.current?.close(); };
  }, []);

  return { connected, subscribe };
}
