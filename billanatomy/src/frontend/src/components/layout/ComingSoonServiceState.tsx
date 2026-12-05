import Link from "next/link";
import { ArrowLeft, Clock } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  VERTICAL_META,
  getActiveServicesForVertical,
  type ServiceMeta,
} from "@/lib/constants";

interface ComingSoonServiceStateProps {
  service: ServiceMeta;
  fallbackHref?: string;
  fallbackLabel?: string;
}

export function ComingSoonServiceState({
  service,
  fallbackHref,
  fallbackLabel,
}: ComingSoonServiceStateProps) {
  const verticalMeta = VERTICAL_META[service.vertical];
  const primaryActive = getActiveServicesForVertical(service.vertical)[0];
  const resolvedFallbackHref =
    fallbackHref ?? primaryActive?.href ?? verticalMeta.href;
  const resolvedFallbackLabel =
    fallbackLabel ??
    (primaryActive ? `Open ${primaryActive.label}` : `Back to ${verticalMeta.label}`);

  return (
    <Card className="mx-auto max-w-xl">
      <CardHeader className="space-y-3 text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-border bg-muted/60">
          <Clock className="h-5 w-5 text-muted-foreground" />
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2">
          <span
            className="h-2.5 w-2.5 rounded-full border border-black/10"
            style={{ backgroundColor: service.color }}
            aria-hidden="true"
          />
          <CardTitle className="text-lg">
            {service.label} ({verticalMeta.label})
          </CardTitle>
          <Badge variant="outline" className="text-xs font-normal">
            Soon · Wave {service.rolloutWave}
          </Badge>
        </div>
        <CardDescription className="mx-auto max-w-md text-sm">
          {service.label} email/PDF parsing and dedicated subsection analytics are
          queued for Wave {service.rolloutWave}. Wave 1 providers are active and
          verified end-to-end first.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap items-center justify-center gap-3 pb-2">
        <Button asChild size="sm">
          <Link href={resolvedFallbackHref} className="gap-1.5">
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>{resolvedFallbackLabel}</span>
          </Link>
        </Button>
        <Button asChild variant="outline" size="sm">
          <Link href={verticalMeta.href}>All {verticalMeta.label}</Link>
        </Button>
      </CardContent>
    </Card>
  );
}
