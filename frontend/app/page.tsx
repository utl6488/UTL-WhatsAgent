import Image from "next/image";

export default function HomePage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-8">
      <Image
        src="/logo-light.png"
        alt="UTL"
        width={200}
        height={80}
        className="block dark:hidden"
        priority
      />
      <Image
        src="/logo-dark.png"
        alt="UTL"
        width={200}
        height={80}
        className="hidden dark:block"
        priority
      />
      <h1 className="mt-6 text-4xl font-bold tracking-tight">UTL-WhatsAgent</h1>
      <p className="mt-4 text-lg text-muted-foreground">
        AI-powered WhatsApp customer support platform
      </p>
    </main>
  );
}
