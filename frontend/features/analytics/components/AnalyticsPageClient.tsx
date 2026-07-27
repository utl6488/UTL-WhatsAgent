"use client";

import { Suspense } from "react";
import dynamic from "next/dynamic";
import { useSearchParams } from "next/navigation";
import { format, subDays } from "date-fns";
import { PageHeader } from "@/components/layout/PageHeader";
import { Skeleton } from "@/components/ui/skeleton";
import { DateRangePicker } from "./DateRangePicker";

const VolumeSection = dynamic(
  () =>
    import("./VolumeSection").then((mod) => ({ default: mod.VolumeSection })),
  {
    ssr: false,
    loading: () => <SectionSkeleton />,
  }
);

const ResolutionSection = dynamic(
  () =>
    import("./ResolutionSection").then((mod) => ({
      default: mod.ResolutionSection,
    })),
  {
    ssr: false,
    loading: () => <SectionSkeleton />,
  }
);

const CsatSection = dynamic(
  () => import("./CsatSection").then((mod) => ({ default: mod.CsatSection })),
  {
    ssr: false,
    loading: () => <SectionSkeleton />,
  }
);

const TopIntentsTable = dynamic(
  () =>
    import("./TopIntentsTable").then((mod) => ({
      default: mod.TopIntentsTable,
    })),
  {
    ssr: false,
    loading: () => <SectionSkeleton />,
  }
);

const AgentLeaderboard = dynamic(
  () =>
    import("./AgentLeaderboard").then((mod) => ({
      default: mod.AgentLeaderboard,
    })),
  {
    ssr: false,
    loading: () => <SectionSkeleton />,
  }
);

function SectionSkeleton() {
  return <Skeleton className="h-[400px] w-full rounded-xl" />;
}

function AnalyticsContent() {
  const searchParams = useSearchParams();

  const from =
    searchParams.get("from") ?? format(subDays(new Date(), 30), "yyyy-MM-dd");
  const to = searchParams.get("to") ?? format(new Date(), "yyyy-MM-dd");
  const range = { from, to };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <PageHeader
          title="Analytics"
          description="Monitor conversation volume, resolution, and satisfaction"
        />
        <DateRangePicker />
      </div>

      <div className="space-y-8">
        <VolumeSection range={range} />
        <ResolutionSection range={range} />
        <CsatSection range={range} />
        <div className="grid gap-6 xl:grid-cols-2">
          <TopIntentsTable range={range} />
          <AgentLeaderboard range={range} />
        </div>
      </div>
    </div>
  );
}

export function AnalyticsPageClient() {
  return (
    <Suspense fallback={<AnalyticsFallback />}>
      <AnalyticsContent />
    </Suspense>
  );
}

function AnalyticsFallback() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-8 w-72" />
      </div>
      <div className="space-y-8">
        <SectionSkeleton />
        <SectionSkeleton />
      </div>
    </div>
  );
}
