import { ReactNode, useCallback, useEffect, useMemo, useRef } from "react";

import { BrandHeader } from "@/components/BrandHeader";
import { RailBadges } from "@/components/RailBadges";
import { ReportPanel } from "@/components/ReportPanel";
import { Sidebar } from "@/components/Sidebar";
import { UploadCard } from "@/components/UploadCard";
import { CollapsibleRail } from "@/components/ui/CollapsibleRail";
import { useHotkeys } from "@/lib/useHotkeys";
import { useLocalStorageState } from "@/lib/useLocalStorageState";

type ShellRenderCtx = {
  leftCollapsed: boolean;
  rightCollapsed: boolean;
  focusMode: boolean;
  toggleLeft: () => void;
  toggleRight: () => void;
  toggleFocus: () => void;
  exitFocus: () => void;
};

type AppShellProps = {
  email?: string;
  plan?: string;
  main?: ReactNode;
  sidebar?: ReactNode | ((ctx: ShellRenderCtx) => ReactNode);
  report?: ReactNode | ((ctx: ShellRenderCtx) => ReactNode);
  railIndicators?: {
    needsReview?: number;
    missingCost?: number;
    decision?: "buy" | "no_buy" | "incomplete" | string | null;
    assumptionsChanged?: boolean;
  };
};

function resolveRenderProp(node: AppShellProps["sidebar"], ctx: ShellRenderCtx): ReactNode {
  return typeof node === "function" ? (node as (c: ShellRenderCtx) => ReactNode)(ctx) : node;
}

export function AppShell({ email, plan, main, sidebar, report, railIndicators }: AppShellProps) {
  const [leftCollapsed, setLeftCollapsed] = useLocalStorageState<boolean>("pma_ui_left_collapsed", false);
  const [rightCollapsed, setRightCollapsed, rightHasStored] = useLocalStorageState<boolean>("pma_ui_right_collapsed", false);
  const [focusMode, setFocusMode] = useLocalStorageState<boolean>("pma_ui_focus_mode", false);

  const preFocusRef = useRef<{ left: boolean; right: boolean } | null>(null);
  const leftTouchedRef = useRef(false);
  const rightTouchedRef = useRef(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const applyResponsiveDefault = () => {
      if (!rightHasStored && !rightTouchedRef.current) {
        setRightCollapsed(window.innerWidth < 1200);
      }
    };
    applyResponsiveDefault();
    window.addEventListener("resize", applyResponsiveDefault);
    return () => window.removeEventListener("resize", applyResponsiveDefault);
  }, [rightHasStored, setRightCollapsed]);

  useEffect(() => {
    if (!focusMode) {
      if (preFocusRef.current) {
        setLeftCollapsed(preFocusRef.current.left);
        setRightCollapsed(preFocusRef.current.right);
        preFocusRef.current = null;
      }
      return;
    }
    if (!preFocusRef.current) {
      preFocusRef.current = { left: leftCollapsed, right: rightCollapsed };
    }
    setLeftCollapsed(true);
    setRightCollapsed(true);
  }, [focusMode, leftCollapsed, rightCollapsed, setLeftCollapsed, setRightCollapsed]);

  const toggleFocus = useCallback(() => {
    setFocusMode((v) => !v);
  }, [setFocusMode]);

  const exitFocus = useCallback(() => {
    setFocusMode(false);
  }, [setFocusMode]);

  const toggleLeft = useCallback(() => {
    leftTouchedRef.current = true;
    if (focusMode && preFocusRef.current) {
      preFocusRef.current.left = !preFocusRef.current.left;
      setFocusMode(false);
      return;
    }
    setLeftCollapsed((v) => !v);
  }, [focusMode, setFocusMode, setLeftCollapsed]);

  const toggleRight = useCallback(() => {
    rightTouchedRef.current = true;
    if (focusMode && preFocusRef.current) {
      preFocusRef.current.right = !preFocusRef.current.right;
      setFocusMode(false);
      return;
    }
    setRightCollapsed((v) => !v);
  }, [focusMode, setFocusMode, setRightCollapsed]);

  useHotkeys(
    [
      { key: "f", handler: toggleFocus },
      { key: "[", shift: true, handler: toggleLeft },
      { key: "]", shift: true, handler: toggleRight },
      { key: "escape", handler: exitFocus }
    ],
    true
  );

  const shellCtx: ShellRenderCtx = useMemo(
    () => ({ leftCollapsed, rightCollapsed, focusMode, toggleLeft, toggleRight, toggleFocus, exitFocus }),
    [leftCollapsed, rightCollapsed, focusMode, toggleLeft, toggleRight, toggleFocus, exitFocus]
  );

  const gridCols = `${leftCollapsed ? 52 : 320}px minmax(0,1fr) ${rightCollapsed ? 52 : 360}px`;

  return (
    <div className="min-h-screen">
      <BrandHeader email={email} plan={plan} focusMode={focusMode} onToggleFocusMode={toggleFocus} />
      <main className="mx-auto grid w-full max-w-[1700px] gap-4 p-4 transition-all" style={{ gridTemplateColumns: gridCols }}>
        <section className="min-w-0 transition-all">
          {leftCollapsed ? (
            <CollapsibleRail side="left" onExpand={toggleLeft} ariaLabel="Expand settings panel">
              <RailBadges side="left" assumptionsChanged={Boolean(railIndicators?.assumptionsChanged)} />
            </CollapsibleRail>
          ) : (
            resolveRenderProp(sidebar, shellCtx) ?? (
              <Sidebar autoPickMode="standard" onChangeAutoPickMode={() => undefined} onNewRun={() => undefined} onCollapse={toggleLeft} />
            )
          )}
        </section>
        <section className="min-w-0 space-y-4">{main ?? <UploadCard runId={null} onUpload={async () => undefined} />}</section>
        <section className="min-w-0 transition-all">
          {rightCollapsed ? (
            <CollapsibleRail side="right" onExpand={toggleRight} ariaLabel="Expand decision panel">
              <RailBadges
                side="right"
                needsReview={Number(railIndicators?.needsReview || 0)}
                missingCost={Number(railIndicators?.missingCost || 0)}
                decision={railIndicators?.decision ?? null}
              />
            </CollapsibleRail>
          ) : (
            resolveRenderProp(report, shellCtx) ?? (
              <ReportPanel
                reportResponse={null}
                canExport={false}
                canShare={false}
                onExportCsv={() => undefined}
                onExportPdf={() => undefined}
                onShare={() => undefined}
                shareUrl={null}
                shareExpiresAt={null}
                allowPartial={true}
                onToggleAllowPartial={() => undefined}
                onJumpReview={() => undefined}
                onJumpMissingCost={() => undefined}
                onCollapse={toggleRight}
              />
            )
          )}
        </section>
      </main>
      <footer className="border-t border-slate-200 bg-white/70 px-6 py-3 text-center text-xs text-slate-600">© Wynn Systems</footer>
    </div>
  );
}
