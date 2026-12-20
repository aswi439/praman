"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import type { Project, Task } from "@/lib/types";

import { SearchIcon } from "./icons";
import { allRouteLinks } from "./workspace-nav";

type Result = { id: string; label: string; hint: string; href: string };

export function SearchBox() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loaded, setLoaded] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  const load = () => {
    if (loaded) return;
    setLoaded(true);
    void Promise.all([api.listProjects(), api.listTasks()])
      .then(([projectResult, taskResult]) => {
        setProjects(projectResult.items);
        setTasks(taskResult.items);
      })
      .catch(() => {
        // Search still works for static routes when the API is offline.
      });
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        load();
        input.current?.focus();
        setOpen(true);
      }
      if (event.key === "Escape") setOpen(false);
    };
    const onClick = (event: MouseEvent) => {
      if (box.current && !box.current.contains(event.target as Node)) setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("mousedown", onClick);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("mousedown", onClick);
    };
  });

  const term = query.trim().toLowerCase();
  const results: Result[] = [
    ...allRouteLinks()
      .filter((item) => !term || item.label.toLowerCase().includes(term) || item.group.toLowerCase().includes(term))
      .map((item) => ({
        id: `route-${item.href}`,
        label: item.label,
        hint: item.group,
        href: item.href,
      })),
    ...projects
      .filter((item) => term && item.name.toLowerCase().includes(term))
      .map((item) => ({ id: `project-${item.id}`, label: item.name, hint: "Project", href: `/projects/${item.id}` })),
    ...tasks
      .filter((item) => term && item.title.toLowerCase().includes(term))
      .map((item) => ({ id: `task-${item.id}`, label: item.title, hint: "Task", href: `/tasks/${item.id}` })),
  ].slice(0, 9);

  const go = (href: string) => {
    setOpen(false);
    setQuery("");
    router.push(href);
  };

  return (
    <div ref={box} className="relative w-full max-w-[440px]">
      <div className="flex h-9 items-center gap-2 rounded-full border border-[#d4d4d8] bg-[#fafafa] px-3 transition-colors focus-within:border-[#0a0a0a] focus-within:bg-white">
        <SearchIcon size={15} className="shrink-0 text-tertiary" />
        <input
          ref={input}
          value={query}
          onFocus={() => {
            load();
            setOpen(true);
          }}
          onChange={(event) => {
            setQuery(event.target.value);
            setOpen(true);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter" && results[0]) go(results[0].href);
          }}
          placeholder="Search pages, projects, tasks…"
          aria-label="Search pages, projects and tasks"
          className="h-full w-full bg-transparent text-[12.5px] text-primary outline-none placeholder:text-tertiary"
        />
        <span className="hidden shrink-0 items-center rounded-md border border-[#e4e4e7] bg-white px-1.5 py-0.5 font-mono text-[10px] font-medium text-tertiary sm:flex">
          Ctrl K
        </span>
      </div>
      {open && query.trim() ? (
        <div className="absolute left-0 right-0 top-[42px] z-50 overflow-hidden rounded-xl border border-[#d4d4d8] bg-surface shadow-popover">
          {results.length === 0 ? (
            <p className="px-4 py-3 text-sm text-secondary">No matches.</p>
          ) : (
            <ul className="max-h-80 overflow-y-auto py-1">
              {results.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => go(item.href)}
                    className="flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left text-[13px] hover:bg-[#f4f4f5]"
                  >
                    <span className="truncate text-primary">{item.label}</span>
                    <span className="shrink-0 text-[10.5px] text-tertiary">{item.hint}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}
    </div>
  );
}
