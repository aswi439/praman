"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { SUPPORTED_LOCALES, translateUiText, type Locale } from "./translator";

const STORAGE_KEY = "dynamism.locale";
const TRANSLATABLE_ATTRS = ["placeholder", "title", "aria-label", "alt"] as const;
type TranslatableAttr = (typeof TRANSLATABLE_ATTRS)[number];

const SKIP_TEXT_TAGS = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "CODE", "PRE", "TEXTAREA", "SVG", "MATH"]);

interface LanguageContextValue {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (text: string) => string;
}

const LanguageContext = createContext<LanguageContextValue | null>(null);

function isValidLocale(value: string | null): value is Locale {
  return value === "en" || value === "hi" || value === "te";
}

function hasNoTranslateAncestor(node: Node | null): boolean {
  let current: Node | null = node;
  while (current) {
    if (current.nodeType === 1) {
      const el = current as Element;
      if (el.hasAttribute("data-no-translate") && el.getAttribute("data-no-translate") !== "false") {
        return true;
      }
      if (SKIP_TEXT_TAGS.has(el.tagName)) {
        return true;
      }
    }
    current = current.parentNode;
  }
  return false;
}

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  const originalTextMap = useRef(new WeakMap<Text, string>());
  const lastAppliedTextMap = useRef(new WeakMap<Text, string>());
  const originalAttrMap = useRef(new WeakMap<Element, Partial<Record<TranslatableAttr, string>>>());
  const lastAppliedAttrMap = useRef(new WeakMap<Element, Partial<Record<TranslatableAttr, string>>>());
  const hasTranslatedRef = useRef(false);

  // Hydrate locale preference on mount after initial render to avoid SSR hydration mismatch.
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (isValidLocale(saved) && saved !== "en") {
        setLocaleState(saved);
      }
    } catch {
      // Ignore storage access restrictions
    }
  }, []);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage access restrictions
    }
  }, []);

  const t = useCallback((text: string) => translateUiText(text, locale), [locale]);

  const applyTextNode = useCallback((node: Text, targetLocale: Locale) => {
    if (hasNoTranslateAncestor(node.parentNode)) return;
    const currentVal = node.nodeValue ?? "";
    const lastApplied = lastAppliedTextMap.current.get(node);

    // If React or app code mutated this node to a new value, treat it as the fresh source string.
    if (!originalTextMap.current.has(node) || (lastApplied !== undefined && currentVal !== lastApplied)) {
      originalTextMap.current.set(node, currentVal);
    }

    const original = originalTextMap.current.get(node) ?? currentVal;
    if (!original.trim()) return;

    const translated = targetLocale === "en" ? original : translateUiText(original, targetLocale);
    if (currentVal !== translated) {
      lastAppliedTextMap.current.set(node, translated);
      node.nodeValue = translated;
    } else {
      lastAppliedTextMap.current.set(node, translated);
    }
  }, []);

  const applyElementAttrs = useCallback((el: Element, targetLocale: Locale) => {
    if (el.hasAttribute("data-no-translate") && el.getAttribute("data-no-translate") !== "false") return;
    // Skip attribute translation if inside a data-no-translate block (except interactive controls directly).
    if (el.closest('[data-no-translate]:not([data-no-translate="false"])')) return;

    for (const attr of TRANSLATABLE_ATTRS) {
      if (!el.hasAttribute(attr)) continue;
      const currentAttrVal = el.getAttribute(attr) ?? "";
      let origStore = originalAttrMap.current.get(el);
      let lastStore = lastAppliedAttrMap.current.get(el);
      if (!origStore) {
        origStore = {};
        originalAttrMap.current.set(el, origStore);
      }
      if (!lastStore) {
        lastStore = {};
        lastAppliedAttrMap.current.set(el, lastStore);
      }

      if (origStore[attr] === undefined || (lastStore[attr] !== undefined && currentAttrVal !== lastStore[attr])) {
        origStore[attr] = currentAttrVal;
      }

      const original = origStore[attr] ?? currentAttrVal;
      if (!original.trim()) continue;

      const translated = targetLocale === "en" ? original : translateUiText(original, targetLocale);
      lastStore[attr] = translated;
      if (currentAttrVal !== translated) {
        el.setAttribute(attr, translated);
      }
    }
  }, []);

  const processSubtree = useCallback(
    (root: Node, targetLocale: Locale) => {
      if (root.nodeType === 3) {
        applyTextNode(root as Text, targetLocale);
        return;
      }
      if (root.nodeType !== 1) return;

      const rootEl = root as Element;
      applyElementAttrs(rootEl, targetLocale);

      if (hasNoTranslateAncestor(rootEl)) return;

      const doc = rootEl.ownerDocument ?? document;
      const walker = doc.createTreeWalker(rootEl, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
      let current: Node | null = walker.nextNode();
      while (current) {
        if (current.nodeType === 3) {
          applyTextNode(current as Text, targetLocale);
        } else if (current.nodeType === 1) {
          applyElementAttrs(current as Element, targetLocale);
        }
        current = walker.nextNode();
      }
    },
    [applyElementAttrs, applyTextNode],
  );

  useEffect(() => {
    if (typeof document === "undefined") return;
    document.documentElement.lang = locale;

    if (locale === "en") {
      // Restore previously translated nodes once when switching back from HI/TE -> EN,
      // and avoid attaching a page-wide MutationObserver during normal English usage.
      if (hasTranslatedRef.current && document.body) {
        processSubtree(document.body, "en");
        hasTranslatedRef.current = false;
      }
      return;
    }

    hasTranslatedRef.current = true;
    if (document.body) {
      processSubtree(document.body, locale);
    }

    if (typeof MutationObserver === "undefined" || !document.body) return;

    const observer = new MutationObserver((mutations) => {
      for (const mutation of mutations) {
        if (mutation.type === "characterData") {
          const textNode = mutation.target as Text;
          const last = lastAppliedTextMap.current.get(textNode);
          if (textNode.nodeValue !== last) {
            applyTextNode(textNode, locale);
          }
        } else if (mutation.type === "attributes" && mutation.target.nodeType === 1) {
          const el = mutation.target as Element;
          const attr = mutation.attributeName as TranslatableAttr | null;
          if (attr && TRANSLATABLE_ATTRS.includes(attr)) {
            const last = lastAppliedAttrMap.current.get(el)?.[attr];
            if ((el.getAttribute(attr) ?? "") !== last) {
              applyElementAttrs(el, locale);
            }
          }
        } else if (mutation.type === "childList") {
          mutation.addedNodes.forEach((added) => {
            processSubtree(added, locale);
          });
        }
      }
    });

    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: [...TRANSLATABLE_ATTRS],
    });

    return () => observer.disconnect();
  }, [applyElementAttrs, applyTextNode, locale, processSubtree]);

  const value = useMemo<LanguageContextValue>(() => ({ locale, setLocale, t }), [locale, setLocale, t]);

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  if (!ctx) {
    throw new Error("useLanguage must be used within a LanguageProvider");
  }
  return ctx;
}

export function useOptionalLanguage(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  return (
    ctx ?? {
      locale: "en",
      setLocale: () => {},
      t: (text: string) => text,
    }
  );
}

export function LanguageSwitcher({ compact = false }: { compact?: boolean }) {
  const { locale, setLocale, t } = useOptionalLanguage();

  return (
    <div
      role="group"
      aria-label={t("Language")}
      data-testid="language-switcher"
      data-no-translate="true"
      className={`inline-flex items-center rounded-full border border-[#d4d4d8] bg-white p-0.5 shadow-[0_1px_2px_rgba(10,10,10,0.04)] ${
        compact ? "gap-0.5" : "gap-1"
      }`}
    >
      {SUPPORTED_LOCALES.map((item) => {
        const active = locale === item.code;
        return (
          <button
            key={item.code}
            type="button"
            data-testid={`lang-${item.code}`}
            aria-pressed={active}
            title={item.nativeName}
            onClick={() => setLocale(item.code)}
            className={`rounded-full px-2.5 py-1 text-[11px] font-semibold leading-none transition-colors ${
              active
                ? "bg-[#fb0000] text-white"
                : "text-[#0a0a0a] hover:bg-[#f4f4f5]"
            }`}
          >
            {compact ? item.shortLabel : `${item.shortLabel}`}
          </button>
        );
      })}
    </div>
  );
}
