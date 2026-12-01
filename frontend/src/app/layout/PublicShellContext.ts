import { createContext, useContext } from "react";

interface PublicShellState {
  /**
   * Prefix of the shell's in-page anchors. Empty on the landing page, where `#faq` is enough;
   * on an inner page the landing page's own path (`/en`), so `/en#faq` leads back to it.
   */
  anchorBase: string;
}

const PublicShellContext = createContext<PublicShellState>({ anchorBase: "" });

export const PublicShellProvider = PublicShellContext.Provider;

export function useLandingAnchorBase(): string {
  return useContext(PublicShellContext).anchorBase;
}
