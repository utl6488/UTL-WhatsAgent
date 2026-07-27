"use client";

import Link from "next/link";
import Image from "next/image";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { cn } from "@/lib/utils";

interface AuthCardProps {
  title: string;
  description?: string;
  footer?: { text: string; linkText: string; href: string };
  children: React.ReactNode;
  className?: string;
}

export function AuthCard({
  title,
  description,
  footer,
  children,
  className,
}: AuthCardProps) {
  return (
    <Card className={cn("w-full max-w-md", className)}>
      <CardHeader className="text-center">
        <div className="mb-2 flex justify-center">
          <Image
            src="/logo-light.png"
            alt="UTL"
            width={100}
            height={40}
            className="block dark:hidden"
            style={{ width: "auto", height: "auto" }}
          />
          <Image
            src="/logo-dark.png"
            alt="UTL"
            width={100}
            height={40}
            className="hidden dark:block"
            style={{ width: "auto", height: "auto" }}
          />
        </div>
        <CardTitle className="text-xl">{title}</CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent>{children}</CardContent>
      {footer && (
        <CardFooter className="justify-center gap-1 text-sm text-muted-foreground">
          <span>{footer.text}</span>
          <Link
            href={footer.href}
            className="font-medium text-primary underline-offset-4 hover:underline"
          >
            {footer.linkText}
          </Link>
        </CardFooter>
      )}
    </Card>
  );
}
