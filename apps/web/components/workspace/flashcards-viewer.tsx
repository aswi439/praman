"use client";

import { useEffect, useState } from "react";

import { API_BASE } from "@/lib/api";
import type { ArtifactEntry } from "@/lib/deliverable-types";

function withCloseBridge(html: string): string {
  return html.replace("</head>", '<script>window.__EMBED_CLOSE__ = true;</script>\n</head>');
}

export function FlashcardsArtifactPreview({
  artifact,
  allowSecurityConfirm,
}: {
  artifact: ArtifactEntry;
  allowSecurityConfirm: boolean;
}) {
  const isBlocked = Boolean(artifact.security?.release_blocked);
  const shouldAutoLoad = !isBlocked || allowSecurityConfirm;
  const [html, setHtml] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);

  const fetchHtml = async (confirmSecurity: boolean) => {
    setLoading(true);
    setError(null);
    try {
      const qs = confirmSecurity ? "?confirm_security=1" : "";
      const response = await fetch(`${API_BASE}/artifacts/${encodeURIComponent(artifact.id)}/download${qs}`, {
        credentials: "include",
        cache: "no-store",
      });
      if (!response.ok) {
        let message = `Flashcards preview blocked (HTTP ${response.status}).`;
        try {
          const body = await response.json();
          if (body?.detail) message = String(body.detail);
        } catch {
          // ignore non-json error body
        }
        setError(message);
        return;
      }
      const text = await response.text();
      setHtml(text);
    } catch {
      setError("Could not load the flashcards preview.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (shouldAutoLoad && !html && !loading) {
      void fetchHtml(allowSecurityConfirm && isBlocked);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [artifact.id, shouldAutoLoad, allowSecurityConfirm]);

  useEffect(() => {
    if (!expanded) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setExpanded(false);
    };
    const onMessage = (event: MessageEvent) => {
      if (event.data && (event.data as { type?: string }).type === "dynamism-flashcards-close") {
        setExpanded(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("message", onMessage);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("message", onMessage);
    };
  }, [expanded]);

  if (!html && loading) {
    return <div className="skeleton mt-3 h-[540px] w-full rounded-2xl" />;
  }

  if (!html) {
    return (
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#fde68a] bg-[#fffbeb] px-3 py-2 text-[12px] text-[#92400e]">
        <span>{error ?? "Flashcards preview is paused because this file has a security alert."}</span>
        <button type="button" className="btn-secondary !py-1 text-xs" onClick={() => void fetchHtml(true)}>
          Load flashcards preview
        </button>
      </div>
    );
  }

  return (
    <div className="mt-3 space-y-2">
      <div className="overflow-hidden rounded-2xl border border-[#2d2f35] bg-[#1f2022] shadow-[0_10px_30px_rgba(10,10,10,0.16)]">
        <iframe
          title={`${artifact.filename} interactive flashcards`}
          srcDoc={html}
          className="h-[540px] w-full border-0 bg-[#1f2022]"
          sandbox="allow-scripts allow-downloads allow-modals allow-popups allow-fullscreen"
          loading="lazy"
        />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11.5px] text-tertiary">
          Space to flip · ← / → to navigate · Good / Bad content feedback
        </span>
        <button type="button" className="btn-primary !py-1.5 text-xs" onClick={() => setExpanded(true)}>
          Open flashcards
        </button>
      </div>

      {expanded ? (
        <div
          className="fixed inset-0 z-[95] flex items-center justify-center bg-black/75 p-3 backdrop-blur-[3px] sm:p-6"
          role="dialog"
          aria-modal="true"
          aria-label="Interactive flashcards"
          onClick={(event) => {
            if (event.target === event.currentTarget) setExpanded(false);
          }}
        >
          <div className="h-[92vh] w-full max-w-[1500px] overflow-hidden rounded-2xl border border-[#34363c] bg-[#1f2022] shadow-[0_32px_90px_rgba(0,0,0,0.55)]">
            <iframe
              title={`${artifact.filename} full screen flashcards`}
              srcDoc={withCloseBridge(html)}
              className="h-full w-full border-0 bg-[#1f2022]"
              sandbox="allow-scripts allow-downloads allow-modals allow-popups allow-fullscreen"
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}
