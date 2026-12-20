"use client";

/**
 * The screen's own error boundary.
 *
 * Without this, a render error anywhere inside a screen unmounts the whole
 * tree and leaves a white page — which reads as "it logged me out" or "the
 * app is dead", and hides the fact that the core is still running and the
 * session is still valid. §48.9's rule (a failure names what happened) applies
 * to the terminal's own bugs too.
 */

import { useEffect } from "react";

export default function ScreenError({ error, reset }: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // the console keeps the stack; the card keeps the truth in plain words
    console.error("screen error:", error);
  }, [error]);

  return (
    <div className="auth-screen">
      <div className="auth-card">
        <div className="auth-mark">
          <div className="glyph" aria-hidden="true">EC</div>
          <div className="name">
            Emporion Chronos
            <span>this screen stopped</span>
          </div>
        </div>

        <h1 className="auth-title">Something broke here</h1>
        <p className="auth-lead">
          The core is still running and your session is still valid — this is a
          failure in drawing one screen. Nothing was sent to a venue.
        </p>

        <div className="auth-banner" role="alert">
          {error.message || "unknown error"}
          {error.digest ? ` (digest ${error.digest})` : ""}
        </div>

        <div style={{ display: "flex", gap: 8 }}>
          <button className="primary" style={{ flex: 1, padding: 10 }} onClick={reset}>
            try this screen again
          </button>
          <a href="/trade" style={{ flex: 1, padding: 10, textAlign: "center",
                                    border: "1px solid var(--border)", borderRadius: 4,
                                    color: "var(--text)", textDecoration: "none" }}>
            back to the terminal
          </a>
        </div>

        <div className="auth-foot">
          if it keeps happening, sign out and in again — Settings → Security
          shows every signed-in device
        </div>
      </div>
    </div>
  );
}
