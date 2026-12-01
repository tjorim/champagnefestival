import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useScrollToHash } from "@/hooks/useScrollToHash";

describe("useScrollToHash", () => {
  const scrollIntoView = vi.fn();

  beforeEach(() => {
    vi.useFakeTimers();
    Element.prototype.scrollIntoView = scrollIntoView;
    document.body.innerHTML = '<section id="faq"></section>';
  });
  afterEach(() => {
    vi.useRealTimers();
    scrollIntoView.mockReset();
    window.history.pushState({}, "", "/");
    document.body.innerHTML = "";
  });

  it("scrolls to the fragment's section once ready, and again once the layout settled", async () => {
    window.history.pushState({}, "", "/en#faq");
    renderHook(() => useScrollToHash(true));

    await vi.advanceTimersByTimeAsync(20);
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(700);
    expect(scrollIntoView).toHaveBeenCalledTimes(2);
  });

  it("waits for the section to exist", async () => {
    window.history.pushState({}, "", "/en#late");
    renderHook(() => useScrollToHash(true));
    await vi.advanceTimersByTimeAsync(100);
    expect(scrollIntoView).not.toHaveBeenCalled();

    document.body.insertAdjacentHTML("beforeend", '<section id="late"></section>');
    await vi.advanceTimersByTimeAsync(40);
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
  });

  it("does nothing without a fragment or before it is ready", async () => {
    window.history.pushState({}, "", "/en");
    renderHook(() => useScrollToHash(true));
    window.history.pushState({}, "", "/en#faq");
    renderHook(() => useScrollToHash(false));
    await vi.advanceTimersByTimeAsync(1000);
    expect(scrollIntoView).not.toHaveBeenCalled();
  });

  it("leaves the page alone once the visitor scrolls", async () => {
    window.history.pushState({}, "", "/en#faq");
    renderHook(() => useScrollToHash(true));
    await vi.advanceTimersByTimeAsync(20);
    window.dispatchEvent(new Event("wheel"));
    await vi.advanceTimersByTimeAsync(700);
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
  });
});
