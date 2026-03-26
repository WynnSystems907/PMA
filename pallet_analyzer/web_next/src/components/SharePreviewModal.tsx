import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

type SharePreviewModalProps = {
  open: boolean;
  url: string | null;
  expiresAt: string | null;
  onClose: () => void;
};

export function SharePreviewModal({ open, url, expiresAt, onClose }: SharePreviewModalProps) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <Card className="w-full max-w-xl">
        <CardHeader>
          <CardTitle>Preview share link</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          <p>This link is read-only, watermarked, and limited rows for FREE plan sharing.</p>
          <div className="rounded bg-slate-100 p-2 font-mono text-xs break-all">{url ?? "No URL"}</div>
          {expiresAt ? <p className="text-xs text-slate-600">Expires: {expiresAt}</p> : null}
          <div className="flex justify-end gap-2">
            <Button size="sm" variant="secondary" onClick={onClose}>Close</Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
