'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';

const NAV_ITEMS = [
  { href: '/dashboard', label: 'Dashboard', icon: '📊' },
  { href: '/symbols', label: 'Symbol Map', icon: '🔗' },
  { href: '/terminals', label: 'Terminals', icon: '🖥' },
  { href: '/ingestion', label: 'Ingestion', icon: '📥' },
  { href: '/config', label: 'Config', icon: '⚙' },
  { href: '/database', label: 'Database', icon: '🗄' },
  { href: '/brokers', label: 'Brokers', icon: '🏦' },
];

export default function AdminSidebar() {
  const pathname = usePathname();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  const isActive = (href: string) => mounted && (pathname === href || pathname?.startsWith(href + '/'));

  return (
    <aside className="flex w-56 flex-col border-r flex-shrink-0" style={{ borderColor: 'var(--border)', backgroundColor: 'var(--card)' }}>
      <div className="flex h-14 items-center gap-2 border-b px-5 font-semibold tracking-tight" style={{ borderColor: 'var(--border)' }}>
        <span className="text-lg">⚡</span>
        <span>Admin Panel</span>
      </div>
      <nav className="flex-1 overflow-y-auto p-3 space-y-1">
        {NAV_ITEMS.map(item => (
          <Link
            key={item.href}
            href={item.href}
            className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors"
            style={{
              backgroundColor: isActive(item.href) ? 'var(--primary)' : 'transparent',
              color: isActive(item.href) ? 'var(--primary-foreground)' : 'var(--foreground)',
            }}
          >
            <span>{item.icon}</span>
            <span>{item.label}</span>
          </Link>
        ))}
      </nav>
      <div className="border-t px-5 py-3 text-xs" style={{ borderColor: 'var(--border)', color: 'var(--muted-foreground)' }}>
        Trading Bot v1.0
      </div>
    </aside>
  );
}
