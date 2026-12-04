"use client";
import { useState, useEffect } from "react";

export function useSystemStats() {
  const [stats, setStats] = useState({
    cpu: 30,
    memory: 45,
    disk: 60,
    network: 20,
  });

  useEffect(() => {
    // Mock dynamic system stats updates
    const interval = setInterval(() => {
      setStats((prev) => ({
        cpu: Math.min(100, Math.max(0, prev.cpu + (Math.random() * 10 - 5))),
        memory: Math.min(100, Math.max(0, prev.memory + (Math.random() * 4 - 2))),
        disk: prev.disk,
        network: Math.min(100, Math.max(0, prev.network + (Math.random() * 20 - 10))),
      }));
    }, 2000);
    return () => clearInterval(interval);
  }, []);

  return stats;
}
