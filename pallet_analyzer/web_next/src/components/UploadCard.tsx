import { Upload } from "lucide-react";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

type UploadCardProps = {
  runId: string | null;
  onUpload: (file: File) => Promise<void>;
  loading?: boolean;
};

export function UploadCard({ runId, onUpload, loading = false }: UploadCardProps) {
  const [file, setFile] = useState<File | null>(null);
  const disabled = useMemo(() => !runId || !file || loading, [runId, file, loading]);

  return (
    <Card className="min-h-[260px]">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Upload className="h-4 w-4" />
          Upload Manifest
        </CardTitle>
        <CardDescription>Upload CSV and run backend auto-pick to populate line statuses.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-2 rounded-lg border border-dashed border-slate-300 bg-slate-50 p-6 text-sm text-slate-600">
          <p>Active run: {runId ?? "Creating..."}</p>
          <Input
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => {
              const nextFile = e.target.files?.[0] ?? null;
              setFile(nextFile);
            }}
          />
        </div>
        <Button
          disabled={disabled}
          onClick={async () => {
            if (!file) {
              return;
            }
            await onUpload(file);
          }}
        >
          {loading ? "Running..." : "Run analysis"}
        </Button>
      </CardContent>
    </Card>
  );
}
