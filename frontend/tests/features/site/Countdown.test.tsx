import { render, screen, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import Countdown from "@/features/site/Countdown";

vi.mock("@/paraglide/messages", () => ({
  m: {
    countdown_months: () => "months",
    countdown_days: () => "days",
    countdown_hours: () => "hours",
    countdown_minutes: () => "minutes",
    countdown_seconds: () => "seconds",
    countdown_loading: () => "Loading...",
    countdown_concluded: () => "Festival concluded",
    countdown_happening: () => "Happening now!",
    countdown_started: () => "Started!",
  },
}));

describe("Countdown component", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("counts in months, days and hours when the festival is more than a month away", async () => {
    vi.setSystemTime(new Date("2026-01-10T12:00:00Z"));
    render(
      <Countdown
        targetDate={new Date("2026-03-15T15:00:00Z")}
        endDate={new Date("2026-03-17T15:00:00Z")}
      />,
    );
    await act(async () => {
      vi.advanceTimersByTime(100);
    });
    expect(screen.getByText("months")).toBeInTheDocument();
    expect(screen.getByText("hours")).toBeInTheDocument();
    expect(screen.queryByText("minutes")).not.toBeInTheDocument();
  });

  it("crosses start, end and hide boundaries without remounting", () => {
    vi.setSystemTime(new Date("2026-10-28T12:00:00Z"));
    const targetDate = new Date(Date.now() + 1000);
    const endDate = new Date(Date.now() + 2000);
    const { container } = render(
      <Countdown targetDate={targetDate} endDate={endDate} autoHideAfterDays={1} />,
    );
    expect(container.querySelector(".countdown-upcoming")).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.getByText("Happening now!")).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(2000));
    expect(screen.getByText("Festival concluded")).toBeInTheDocument();
    vi.setSystemTime(new Date(endDate.getTime() + 86_400_001));
    act(() => vi.advanceTimersByTime(1000));
    expect(container).toBeEmptyDOMElement();
  });

  it("renders countdown div with aria-live polite attribute", async () => {
    const futureDate = new Date(Date.now() + 90 * 24 * 60 * 60 * 1000);
    const endDate = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000);
    const { container } = render(<Countdown targetDate={futureDate} endDate={endDate} />);
    await act(async () => {
      vi.advanceTimersByTime(100);
    });
    const countdownDiv = container.querySelector(".countdown");
    expect(countdownDiv).toBeInTheDocument();
    expect(countdownDiv).toHaveAttribute("aria-live", "polite");
  });

  it('shows "concluded" when festival has ended but is within autoHideAfterDays', async () => {
    const endDate = new Date(Date.now() - 2 * 24 * 60 * 60 * 1000);
    const pastStartDate = new Date(Date.now() - 5 * 24 * 60 * 60 * 1000);
    render(<Countdown targetDate={pastStartDate} endDate={endDate} />);
    await act(async () => {
      vi.advanceTimersByTime(100);
    });
    expect(screen.getByText("Festival concluded")).toBeInTheDocument();
  });

  it("renders nothing when festival ended and autoHideAfterDays has passed", async () => {
    const endDate = new Date(Date.now() - 35 * 24 * 60 * 60 * 1000);
    const pastStartDate = new Date(Date.now() - 40 * 24 * 60 * 60 * 1000);
    const { container } = render(<Countdown targetDate={pastStartDate} endDate={endDate} />);
    await act(async () => {
      vi.advanceTimersByTime(100);
    });
    expect(container.querySelector(".countdown")).toBeNull();
  });

  it("throws error for invalid date string", () => {
    const endDate = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000);
    expect(() => render(<Countdown targetDate="not-a-date" endDate={endDate} />)).toThrow();
  });
});
