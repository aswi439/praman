"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import {
  useAskDynamism,
  AssistantActionCard,
  AssistantComposer,
  AssistantMessages,
  ChatLowerBackdrop,
} from "../assistant/ask-dynamism";
import { EmptyState } from "../empty-state";
import { PlusIcon, SparklesIcon } from "../icons";

const SUGGESTIONS = [
  { label: "Start a technical report", href: "/transformations/new", hint: "Create a transformation from sources" },
  { label: "Browse deliverables", href: "/deliverables", hint: "165+ output definitions" },
  { label: "Test retrieval", href: "/knowledge/playground", hint: "Grounded answers with citations" },
  { label: "Manage local models", href: "/models", hint: "Model hub and runtime" },
];

export function AssistantPage() {
  const {
    conversations,
    activeId,
    setActiveId,
    newConversation,
    refreshConversations,
    suggestedAction,
    pathname,
  } = useAskDynamism();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    void refreshConversations().finally(() => setReady(true));
  }, [refreshConversations]);

  return (
    <div className="page-shell">
      <div className="flex flex-col gap-3 border-b border-subtle pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">INTELLIGENCE</p>
          <h1 className="mt-0.5 text-[22px] font-semibold tracking-[-0.01em] text-primary">Ask DYNAMISM</h1>
          <p className="mt-1 max-w-2xl text-[13px] text-secondary">
            Your product companion. It uses the local Model Router, sees the current page context and can help with
            planning, navigation and explanations. It cannot approve or export work.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-primary text-xs" onClick={() => void newConversation()}>
            <PlusIcon size={14} /> New conversation
          </button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[260px_minmax(0,1fr)] xl:grid-cols-[280px_minmax(0,1fr)]">
        <aside className="panel flex flex-col !p-3">
          <h2 className="px-2 pt-1 text-[13px] font-semibold text-primary">Conversations</h2>
          <div className="mt-2 flex flex-col gap-1 overflow-y-auto">
            {!ready ? <p className="px-2 text-[12px] text-tertiary">Loading…</p> : null}
            {ready && conversations.length === 0 ? (
              <p className="px-2 text-[12px] text-tertiary">No conversations yet. Send a message to create one.</p>
            ) : null}
            {conversations.map((conversation) => (
              <button
                key={conversation.id}
                type="button"
                onClick={() => setActiveId(conversation.id)}
                className={`rounded-lg px-2.5 py-2 text-left transition-colors ${
                  activeId === conversation.id ? "bg-[#f4f4f5] text-[#0a0a0a]" : "text-secondary hover:bg-[#fafafa]"
                }`}
              >
                <span className="block truncate text-[12.5px] font-medium">{conversation.title}</span>
                <span className="mt-0.5 block text-[10.5px] text-tertiary">
                  {conversation.message_count} message(s) ·{" "}
                  {conversation.updated_at ? new Date(conversation.updated_at).toLocaleDateString() : ""}
                </span>
              </button>
            ))}
          </div>
          <div className="mt-3 border-t border-subtle pt-3">
            <p className="px-2 text-[11px] font-semibold text-secondary">Try an action</p>
            <div className="mt-1.5 flex flex-col gap-1">
              {SUGGESTIONS.map((item) => (
                <Link key={item.href} href={item.href} className="rounded-lg px-2.5 py-2 hover:bg-[#fafafa]">
                  <span className="block text-[12px] font-medium text-primary">{item.label}</span>
                  <span className="block text-[10.5px] text-tertiary">{item.hint}</span>
                </Link>
              ))}
            </div>
          </div>
        </aside>

        <section className="panel relative flex min-h-[70vh] flex-col overflow-hidden bg-[#f4f4f6] !p-0">
          <ChatLowerBackdrop />
          <header className="relative z-20 flex items-center gap-2.5 border-b border-subtle bg-white px-4 py-3">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#fff5f5] text-[#fb0000]">
              <SparklesIcon size={16} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-semibold text-primary">DYNAMISM companion</p>
              <p className="truncate text-[11px] text-tertiary">Current page: {pathname}</p>
            </div>
            <span className="hidden rounded-full border border-[#e4e4e7] bg-white px-2.5 py-1 text-[10.5px] font-medium text-[#0a0a0a] sm:inline">
              Local inference only
            </span>
          </header>
          <AssistantMessages />
          {suggestedAction ? <AssistantActionCard action={suggestedAction} /> : null}
          <AssistantComposer />
        </section>
      </div>

      {!ready ? (
        <EmptyState title="Connecting to the local assistant" description="The assistant uses the local API. If the API is offline, start the stack and refresh." />
      ) : null}
    </div>
  );
}
