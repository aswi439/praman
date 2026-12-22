"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { ApiError, api, streamAssistantMessage } from "@/lib/api";
import type { Conversation, Message } from "@/lib/types";

import { ArrowRightIcon, ChatIcon, SendIcon } from "../icons";
import { GradientASCII } from "../ui/gradient-ascii";
import { MeshGradientSVG } from "../ui/shader-svg";
import { workspaceForPath } from "../workspace-nav";

const CONVERSATION_KEY = "dynamism.ask.conversationId";

interface NavAction {
  label: string;
  href: string;
  description: string;
}

const NAV_RULES: { pattern: RegExp; action: NavAction }[] = [
  {
    pattern: /\b(local model|models?|model hub|ollama|runtime|router)\b/i,
    action: { label: "Open AI Infrastructure", href: "/models", description: "Manage local models, runtime health and the Model Router." },
  },
  {
    pattern: /\b(new transformation|create|convert|conversion|upload|start)\b/i,
    action: { label: "Open Create", href: "/transformations/new", description: "Start a content transformation or a file conversion." },
  },
  {
    pattern: /\b(review|approve|approval|export)\b/i,
    action: { label: "Open Review Queue", href: "/review", description: "Inspect, edit, approve and export generated outputs." },
  },
  {
    pattern: /\b(project|projects)\b/i,
    action: { label: "Open Projects", href: "/projects", description: "Organise tasks, documents and project knowledge." },
  },
  {
    pattern: /\b(deliverable|deliverables|catalogue|catalog)\b/i,
    action: { label: "Open Deliverables", href: "/deliverables", description: "Browse the deliverable catalogue and supported formats." },
  },
  {
    pattern: /\b(document|documents|source|library)\b/i,
    action: { label: "Open Documents", href: "/documents", description: "Find source documents and their processing state." },
  },
  {
    pattern: /\b(output|outputs|artifact|artifacts)\b/i,
    action: { label: "Open Outputs", href: "/outputs", description: "Find generated artifacts and their validation state." },
  },
  {
    pattern: /\b(template|templates)\b/i,
    action: { label: "Open Templates", href: "/templates", description: "Inspect layout templates bound to deliverables." },
  },
  {
    pattern: /\b(knowledge|rag|retrieval|index|playground)\b/i,
    action: { label: "Open Knowledge", href: "/knowledge", description: "Index sources and test grounded retrieval." },
  },
  {
    pattern: /\b(evidence|claim|claims|ces)\b/i,
    action: { label: "Open Evidence Center", href: "/evidence", description: "Inspect evidence, claims and contradictions." },
  },
  {
    pattern: /\b(agent|agents)\b/i,
    action: { label: "Open Agents", href: "/agents", description: "Inspect specialist agents and run them." },
  },
  {
    pattern: /\b(skill|skills)\b/i,
    action: { label: "Open Skills", href: "/skills", description: "Inspect reusable skills and their contracts." },
  },
  {
    pattern: /\b(workflow|orchestrat|multi-agent|pipeline)\b/i,
    action: { label: "Open Orchestrator", href: "/orchestrator", description: "Plan and run multi-agent workflows." },
  },
  {
    pattern: /\b(security|access|policy|policies|privacy)\b/i,
    action: { label: "Open Security Center", href: "/security", description: "Inspect security findings, gates and policies." },
  },
  {
    pattern: /\b(audit|log|logs|activity)\b/i,
    action: { label: "Open Audit Logs", href: "/audit", description: "Review security events and review activity." },
  },
  {
    pattern: /\b(evaluation|evaluations|quality|benchmark|metrics)\b/i,
    action: { label: "Open Evaluations", href: "/evaluations", description: "Inspect measured runtime and quality information." },
  },
  {
    pattern: /\b(analytics|usage|statistics|stats)\b/i,
    action: { label: "Open Analytics", href: "/analytics", description: "View local metrics and workspace counts." },
  },
  {
    pattern: /\b(settings?|configuration|system)\b/i,
    action: { label: "Open Settings", href: "/settings", description: "Inspect local configuration and system readiness." },
  },
];

function navigationFor(text: string): NavAction | null {
  for (const rule of NAV_RULES) {
    if (rule.pattern.test(text)) return rule.action;
  }
  return null;
}

function quickPromptsFor(pathname: string): string[] {
  if (pathname === "/transformations/new") {
    return ["Which deliverable should I choose?", "Explain the configuration options.", "How do I start a technical report?"];
  }
  if (pathname.startsWith("/tasks") || pathname.startsWith("/transformations")) {
    return ["Explain the processing stages.", "Why is my output still a draft?", "Where do I approve and export?"];
  }
  if (pathname.startsWith("/documents") || pathname.startsWith("/outputs") || pathname.startsWith("/deliverables")) {
    return ["Help me find an output.", "Which formats are supported?", "What is the difference between a deliverable and a file conversion?"];
  }
  if (pathname.startsWith("/models")) {
    return ["Explain model compatibility.", "What do runtime diagnostics mean?", "How does the Model Router choose a model?"];
  }
  if (pathname.startsWith("/review") || pathname.startsWith("/security") || pathname.startsWith("/evaluations")) {
    return ["Explain this review warning.", "What does approval mean?", "How do I export an approved version?"];
  }
  return ["What can DYNAMISM do?", "How do I create a technical report?", "Where can I manage my local models?"];
}

interface AskContextValue {
  open: boolean;
  setOpen: (value: boolean) => void;
  toggle: () => void;
  conversations: Conversation[];
  activeId: string | null;
  setActiveId: (id: string | null) => void;
  messages: Message[];
  streaming: string | null;
  busy: boolean;
  error: string | null;
  setError: (value: string | null) => void;
  send: (content: string) => Promise<void>;
  newConversation: () => Promise<void>;
  refreshConversations: () => Promise<void>;
  suggestedAction: NavAction | null;
  setSuggestedAction: (value: NavAction | null) => void;
  quickPrompts: string[];
  pathname: string;
}

const AskContext = createContext<AskContextValue | null>(null);

export function AskDynamismProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpenState] = useState(false);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveIdState] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [streaming, setStreaming] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [suggestedAction, setSuggestedAction] = useState<NavAction | null>(null);
  const loaded = useRef(false);
  const activeRef = useRef<string | null>(null);

  activeRef.current = activeId;

  useEffect(() => {
    const shifted = open && pathname !== "/assistant";
    if (shifted) document.documentElement.dataset.assistantOpen = "true";
    else delete document.documentElement.dataset.assistantOpen;
    return () => {
      delete document.documentElement.dataset.assistantOpen;
    };
  }, [open, pathname]);

  const persistActive = useCallback((id: string | null) => {
    activeRef.current = id;
    setActiveIdState(id);
    try {
      if (id) window.localStorage.setItem(CONVERSATION_KEY, id);
      else window.localStorage.removeItem(CONVERSATION_KEY);
    } catch {
      // Storage can be blocked; the session still works in memory.
    }
  }, []);

  const refreshConversations = useCallback(async () => {
    try {
      const result = await api.listConversations();
      setConversations(result.items);
      let stored: string | null = null;
      try {
        stored = window.localStorage.getItem(CONVERSATION_KEY);
      } catch {
        stored = null;
      }
      const current = activeRef.current;
      if (current && result.items.some((item) => item.id === current)) {
        // keep current
      } else if (stored && result.items.some((item) => item.id === stored)) {
        persistActive(stored);
      } else if (result.items.length > 0 && !current) {
        persistActive(result.items[0].id);
      }
    } catch {
      // The assistant remains usable for prompts; sending will show the real error.
    }
  }, [persistActive]);

  useEffect(() => {
    if (loaded.current) return;
    loaded.current = true;
    void refreshConversations();
  }, [refreshConversations]);

  useEffect(() => {
    if (!activeId) {
      setMessages([]);
      return;
    }
    let active = true;
    api
      .getConversation(activeId)
      .then((conversation) => {
        if (active) setMessages(conversation.messages ?? []);
      })
      .catch(() => {
        if (active) setError("Could not open this conversation.");
      });
    return () => {
      active = false;
    };
  }, [activeId]);

  // Keep the panel and the full page in sync when another tab or component changes conversation.
  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === CONVERSATION_KEY) {
        const next = event.newValue;
        if (next && next !== activeRef.current) {
          activeRef.current = next;
          setActiveIdState(next);
        }
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const setActiveId = useCallback(
    (id: string | null) => {
      setError(null);
      persistActive(id);
    },
    [persistActive],
  );

  const setOpen = useCallback((value: boolean) => setOpenState(value), []);
  const toggle = useCallback(() => setOpenState((value) => !value), []);

  const newConversation = useCallback(async () => {
    try {
      const created = await api.createConversation("New conversation");
      setConversations((current) => [created, ...current]);
      persistActive(created.id);
      setMessages([]);
      setError(null);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not create a conversation.");
    }
  }, [persistActive]);

  const send = useCallback(
    async (raw: string) => {
      const content = raw.trim();
      if (!content || busy) return;
      setBusy(true);
      setError(null);
      setStreaming("");
      const action = navigationFor(content);
      setSuggestedAction(action);
      try {
        let conversationId = activeRef.current;
        if (!conversationId) {
          const created = await api.createConversation(content.slice(0, 60) || "New conversation");
          setConversations((current) => [created, ...current]);
          persistActive(created.id);
          conversationId = created.id;
        }
        const workspace = workspaceForPath(pathname);
        const contextLabel = workspace
          ? `[Context: ${workspace.label} workspace, page ${pathname}]`
          : `[Context: page ${pathname}]`;
        const message = `${contextLabel}\n${content}`;
        // Show the user's own text immediately while the stream runs.
        const temp: Message = {
          id: `temp-${Date.now()}`,
          seq: -1,
          role: "user",
          content,
          provider: "user",
          is_mock: false,
          created_at: new Date().toISOString(),
        };
        setMessages((current) => [...current, temp]);
        await streamAssistantMessage(conversationId, message, (delta) => {
          setStreaming((current) => (current ?? "") + delta);
        });
        const refreshed = await api.getConversation(conversationId);
        setMessages(refreshed.messages ?? []);
        const listing = await api.listConversations().catch(() => null);
        if (listing) setConversations(listing.items);
      } catch (cause) {
        if (cause instanceof ApiError) {
          setError(
            cause.status === 0
              ? "The local API is not reachable. Start the DYNAMISM stack and try again."
              : cause.message,
          );
        } else {
          setError("The local model did not answer. Check that the model gateway is running and a model is enabled.");
        }
        const conversationId = activeRef.current;
        if (conversationId) {
          const refreshed = await api.getConversation(conversationId).catch(() => null);
          if (refreshed) setMessages(refreshed.messages ?? []);
        }
      } finally {
        setStreaming(null);
        setBusy(false);
      }
    },
    [busy, pathname, persistActive],
  );

  // Close the side panel when navigating to the full assistant workspace.
  useEffect(() => {
    if (pathname === "/assistant") setOpenState(false);
  }, [pathname]);

  // Keyboard shortcut: Ctrl/Cmd + J opens Ask DYNAMISM.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "j") {
        event.preventDefault();
        setOpenState((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const value = useMemo<AskContextValue>(
    () => ({
      open,
      setOpen,
      toggle,
      conversations,
      activeId,
      setActiveId,
      messages,
      streaming,
      busy,
      error,
      setError,
      send,
      newConversation,
      refreshConversations,
      suggestedAction,
      setSuggestedAction,
      quickPrompts: quickPromptsFor(pathname),
      pathname,
    }),
    [
      open,
      setOpen,
      toggle,
      conversations,
      activeId,
      setActiveId,
      messages,
      streaming,
      busy,
      error,
      send,
      newConversation,
      refreshConversations,
      suggestedAction,
      pathname,
    ],
  );

  return (
    <AskContext.Provider value={value}>
      {children}
      <AskLauncher />
      <AskSidePanel />
    </AskContext.Provider>
  );
}

export function useAskDynamism(): AskContextValue {
  const context = useContext(AskContext);
  if (!context) throw new Error("useAskDynamism must be used inside AskDynamismProvider");
  return context;
}

function AskLauncher() {
  const { open, toggle, pathname } = useAskDynamism();
  if (pathname === "/assistant" || pathname === "/login" || open) return null;
  return (
    <button
      type="button"
      onClick={toggle}
      className="group fixed bottom-3 right-3 z-40 flex flex-col items-center focus:outline-none sm:bottom-4 sm:right-5"
      aria-label="Ask DYNAMISM"
      title="Ask DYNAMISM (Ctrl/Cmd + J)"
    >
      <span className="pointer-events-none mb-1 translate-y-1 rounded-full border border-[#0a0a0a] bg-white px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#0a0a0a] opacity-0 shadow-[2px_2px_0_#0a0a0a] transition-all duration-200 group-hover:translate-y-0 group-hover:opacity-100 group-focus-visible:translate-y-0 group-focus-visible:opacity-100">
        Ask DYNAMISM
      </span>
      <div className="transition-transform duration-200 group-hover:scale-105 group-active:scale-95">
        <MeshGradientSVG compact className="w-[46px] sm:w-[56px]" />
      </div>
    </button>
  );
}

function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === "user";
  const provider = message.provider === "user" ? "you" : message.is_mock ? "test provider" : "local model";
  const visibleContent = isUser ? message.content.replace(/^\[Context:[^\]]*\]\n?/, "") : message.content;
  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        data-role={isUser ? "user" : "assistant"}
        className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed ${
          isUser
            ? "rounded-br-md border border-[#d60000] bg-[#fb0000] text-white shadow-[0_8px_20px_rgba(251,0,0,0.22)]"
            : "rounded-bl-md border border-[#e4e4e7] bg-white text-[#0a0a0a] shadow-[0_6px_18px_rgba(10,10,10,0.08)]"
        }`}
      >
        <p data-no-translate="true" className="whitespace-pre-wrap break-words">{visibleContent}</p>
        <p className={`mt-1.5 text-[10px] ${isUser ? "text-white/80" : "text-[#71717a]"}`}>
          {provider}
          {message.created_at ? ` · ${new Date(message.created_at).toLocaleTimeString()}` : ""}
        </p>
      </div>
    </div>
  );
}

export function ChatLowerBackdrop() {
  return (
    <div
      data-testid="chat-lower-backdrop"
      aria-hidden="true"
      className="pointer-events-none absolute inset-x-0 bottom-0 z-0 h-[25%] overflow-hidden"
    >
      {/* Black dome anchored strictly at the bottom (never extending above the red curve) */}
      <div
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(90% 72% at 50% 106%, #0a0a0a 0%, #0a0a0a 44%, rgba(10, 10, 10, 0) 70%), linear-gradient(to top, #0a0a0a 0%, #0a0a0a 16%, rgba(10, 10, 10, 0) 38%)",
        }}
      />
      {/* Red outward half-curve GradientASCII horizon rising cleanly above the bottom black */}
      <div
        className="absolute inset-0 overflow-hidden"
        style={{
          WebkitMaskImage:
            "radial-gradient(98% 96% at 50% 100%, rgba(0, 0, 0, 1) 0%, rgba(0, 0, 0, 1) 52%, rgba(0, 0, 0, 0.72) 72%, rgba(0, 0, 0, 0.24) 88%, rgba(0, 0, 0, 0) 100%)",
          maskImage:
            "radial-gradient(98% 96% at 50% 100%, rgba(0, 0, 0, 1) 0%, rgba(0, 0, 0, 1) 52%, rgba(0, 0, 0, 0.72) 72%, rgba(0, 0, 0, 0.24) 88%, rgba(0, 0, 0, 0) 100%)",
        }}
      >
        <div
          className="absolute inset-0 opacity-75 blur-xl"
          style={{
            background:
              "radial-gradient(88% 72% at 50% 94%, rgba(251, 0, 0, 0.45), rgba(239, 68, 68, 0.28) 54%, transparent 86%)",
          }}
        />
        <GradientASCII
          colors={["#fb0000", "#ef4444", "#ff6b6b", "#fecaca", "#ffffff"]}
          shape="horizon"
          characters=" .:+*xX0S8#@"
          cellSize={11}
          density={0.88}
          glyphOpacity={0.95}
          gradientOpacity={0.76}
          glow={0.48}
          depthOfField={0.3}
          flicker={0.22}
          softness={0.9}
          scale={1.0}
          flow={1.05}
          speed={0.9}
          grain={0.08}
          mouseInteraction
          scrambleRadius={0.16}
          clickEffect="wave"
          intro={false}
          fontFamily='"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'
        />
      </div>
    </div>
  );
}

export function AssistantMessages({ compact = false }: { compact?: boolean }) {
  const { messages, streaming, busy, error } = useAskDynamism();
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [messages, streaming]);

  return (
    <div ref={scroller} className={`relative z-10 flex-1 space-y-3 overflow-y-auto bg-transparent ${compact ? "p-3.5" : "p-5"}`}>
      {messages.length === 0 && streaming === null ? (
        <div className="flex h-full flex-col items-center justify-center gap-2 text-center">
          <span className="flex h-10 w-10 items-center justify-center rounded-2xl border border-[#e4e4e7] bg-white text-[#fb0000] shadow-sm">
            <ChatIcon size={19} />
          </span>
          <p className="text-sm font-medium text-primary">Ask about DYNAMISM or your work.</p>
          <p className="max-w-xs text-xs text-secondary">
            Answers use the local Model Router. Nothing leaves this machine.
          </p>
        </div>
      ) : null}
      {messages.map((message) => (
        <MessageBubble key={message.id} message={message} />
      ))}
      {streaming !== null ? (
        <div className="flex justify-start">
          <div
            data-role="assistant"
            className="max-w-[88%] rounded-2xl rounded-bl-md border border-[#e4e4e7] bg-white px-3.5 py-2.5 text-[13px] leading-relaxed text-[#0a0a0a] shadow-[0_6px_18px_rgba(10,10,10,0.08)]"
          >
            <p data-no-translate="true" className="whitespace-pre-wrap break-words">{streaming || "…"}</p>
            <p className="mt-1.5 text-[10px] text-[#71717a]">local model · streaming</p>
          </div>
        </div>
      ) : null}
      {busy && streaming === null ? (
        <p className="inline-block rounded-full border border-[#e4e4e7] bg-white/90 px-2.5 py-1 text-[11px] font-medium text-[#52525b] shadow-sm">
          Thinking locally…
        </p>
      ) : null}
      {error ? <p className="rounded-control border border-[#fecaca] bg-[#fff1f2] px-3 py-2 text-xs text-[var(--danger)]">{error}</p> : null}
    </div>
  );
}

export function AssistantComposer({ compact = false }: { compact?: boolean }) {
  const { send, busy, quickPrompts } = useAskDynamism();
  const [draft, setDraft] = useState("");
  const submit = async (value?: string) => {
    const text = (value ?? draft).trim();
    if (!text || busy) return;
    if (!value) setDraft("");
    await send(text);
  };
  return (
    <div className={`relative z-10 bg-transparent ${compact ? "p-3" : "p-4"}`}>
      {quickPrompts.length > 0 ? (
        <div className="mb-2 flex flex-wrap gap-1.5">
          {quickPrompts.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => void submit(prompt)}
              disabled={busy}
              className="rounded-full border border-[#e4e4e7] bg-white/95 px-2.5 py-1 text-[11px] font-medium text-[#0a0a0a] shadow-sm backdrop-blur-md transition-colors hover:border-[#fb0000] hover:bg-[#fb0000] hover:text-white disabled:opacity-50"
            >
              {prompt}
            </button>
          ))}
        </div>
      ) : null}
      <div className="flex items-end gap-2">
        <textarea
          className="field mt-0 min-h-[44px] flex-1 resize-none border border-white/25 bg-white/95 text-[#0a0a0a] shadow-[0_8px_24px_rgba(0,0,0,0.28)] backdrop-blur-md placeholder:text-[#71717a] focus:border-[#fb0000]"
          placeholder="Ask DYNAMISM…"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
              event.preventDefault();
              void submit();
            }
          }}
          aria-label="Message DYNAMISM"
        />
        <button
          type="button"
          className="btn h-[44px] shrink-0 border border-[#fb0000] bg-[#fb0000] font-semibold text-white shadow-[0_4px_14px_rgba(251,0,0,0.35)] hover:border-[#dc2626] hover:bg-[#dc2626] disabled:border-[#fb0000]/60 disabled:bg-[#dc2626]/75 disabled:text-white/90"
          onClick={() => void submit()}
          disabled={busy || !draft.trim()}
        >
          <SendIcon size={15} />
          Send
        </button>
      </div>
      <p className="mt-1.5 text-[10.5px] text-white/75">Ctrl/Cmd + Enter to send · Ctrl/Cmd + J opens the assistant anywhere.</p>
    </div>
  );
}

export function AssistantActionCard({ action }: { action: NavAction }) {
  return (
    <div className="relative z-10 mx-3.5 mb-2 flex items-center justify-between gap-3 rounded-xl border border-[#e4e4e7] bg-white/95 px-3 py-2.5 shadow-sm backdrop-blur-sm">
      <div className="min-w-0">
        <p className="text-xs font-semibold text-[#0a0a0a]">{action.label}</p>
        <p className="truncate text-[11px] text-secondary">{action.description}</p>
      </div>
      <Link href={action.href} className="btn-primary shrink-0 !px-2.5 !py-1.5 text-xs">
        Open
        <ArrowRightIcon size={13} />
      </Link>
    </div>
  );
}

function AskSidePanel() {
  const { open, setOpen, suggestedAction, pathname, setError } = useAskDynamism();
  if (!open || pathname === "/assistant" || pathname === "/login") return null;
  return (
    <div className="fixed inset-x-0 bottom-0 top-0 z-50 flex justify-end sm:inset-auto sm:bottom-5 sm:right-5 sm:top-auto">
      <button
        type="button"
        className="absolute inset-0 bg-[#0a0a0a]/10 sm:hidden"
        aria-label="Close assistant"
        onClick={() => setOpen(false)}
      />
      <section
        className="fade-up relative flex h-full w-full max-w-[400px] flex-col overflow-hidden border border-subtle bg-[#f4f4f6] shadow-popover sm:h-[600px] sm:max-h-[calc(100vh-40px)] sm:rounded-2xl"
        aria-label="Ask DYNAMISM chat panel"
      >
        <ChatLowerBackdrop />
        <header className="relative z-20 flex items-center gap-2.5 border-b border-subtle bg-white px-4 py-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center">
            <MeshGradientSVG compact className="w-7" />
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-primary">Ask DYNAMISM</p>
            <p className="truncate text-[11px] text-tertiary">Local model companion · your page: {pathname}</p>
          </div>
          <Link
            href="/assistant"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-secondary hover:bg-[#f4f4f5] hover:text-primary"
            title="Expand to full assistant"
            aria-label="Expand to full assistant"
            onClick={() => setError(null)}
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
              <path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </Link>
          <button
            type="button"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-secondary hover:bg-[#f4f4f5] hover:text-primary"
            onClick={() => setOpen(false)}
            aria-label="Close assistant"
            title="Close"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
              <path d="M5 5l14 14M19 5 5 19" strokeLinecap="round" />
            </svg>
          </button>
        </header>
        <AssistantMessages compact />
        {suggestedAction ? <AssistantActionCard action={suggestedAction} /> : null}
        <AssistantComposer compact />
      </section>
    </div>
  );
}

// Re-export router for callers that only need the hook type.
export { useRouter };
