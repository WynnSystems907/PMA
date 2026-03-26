import Link from "next/link";

export default function OnboardingPage() {
  return (
    <main className="mx-auto max-w-3xl space-y-4 p-6">
      <h1 className="text-2xl font-semibold">PMA Onboarding</h1>
      <p className="text-sm text-slate-600">Goal: get your first decision report in under 2 minutes.</p>
      <ol className="list-decimal space-y-2 pl-5 text-sm">
        <li>Upload a manifest or use sample manifest.</li>
        <li>Review 1-3 ambiguous rows in Review Queue.</li>
        <li>Confirm decision + max bid in the report panel.</li>
      </ol>
      <Link href="/" className="text-sm text-blue-600 underline">Go to workspace</Link>
    </main>
  );
}
