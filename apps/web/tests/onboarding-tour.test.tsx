import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { LanguageProvider } from "@/components/i18n/language-provider";
import {
  ONBOARDING_STEPS,
  ONBOARDING_STORAGE_KEY,
  OnboardingTour,
  ReplayTourButton,
} from "@/components/onboarding/onboarding-tour";

describe("5-step Onboarding Tour", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("auto-opens once with 5 steps, supports Back/Next/Finish, and persists completion", () => {
    render(
      <LanguageProvider>
        <ReplayTourButton />
        <OnboardingTour />
      </LanguageProvider>,
    );

    expect(ONBOARDING_STEPS).toHaveLength(5);
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByText("1 / 5")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("2 / 5")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByText("1 / 5")).toBeInTheDocument();

    for (let i = 0; i < 4; i += 1) {
      fireEvent.click(screen.getByRole("button", { name: "Next" }));
    }
    expect(screen.getByText("5 / 5")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Finish" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.localStorage.getItem(ONBOARDING_STORAGE_KEY)).toBe("1");

    // Replaying re-opens at step 1
    fireEvent.click(screen.getByTestId("replay-tour-button"));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("1 / 5")).toBeInTheDocument();
  });

  it("closes on Escape and does not auto-open once dismissed", () => {
    const { unmount } = render(
      <LanguageProvider>
        <OnboardingTour />
      </LanguageProvider>,
    );

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.localStorage.getItem(ONBOARDING_STORAGE_KEY)).toBe("1");
    unmount();

    render(
      <LanguageProvider>
        <OnboardingTour />
      </LanguageProvider>,
    );
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
