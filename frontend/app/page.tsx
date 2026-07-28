import Image from "next/image";
import Link from "next/link";
import { ArrowRight } from "lucide-react";

export default function HomePage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-8">
      <Image
        src="/logo-light.png"
        alt="UTL"
        width={200}
        height={80}
        className="block dark:hidden"
        style={{ width: "auto", height: "auto" }}
        priority
      />
      <Image
        src="/logo-dark.png"
        alt="UTL"
        width={200}
        height={80}
        className="hidden dark:block"
        style={{ width: "auto", height: "auto" }}
        priority
      />
      <h1 className="mt-6 text-4xl font-bold tracking-tight">UTL-WhatsAgent</h1>
      <p className="mt-4 text-lg text-muted-foreground">
        AI-powered WhatsApp customer support platform
      </p>
      <Link
        href="/conversations"
        className="mt-8 inline-flex items-center gap-2 rounded-lg bg-primary px-6 py-3 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
      >
        Get Started
        <ArrowRight className="size-4" />
      </Link>
    </main>
  );
}
