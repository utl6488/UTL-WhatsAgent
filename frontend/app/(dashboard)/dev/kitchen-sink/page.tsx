"use client";

import { useState } from "react";
import {
  Plus,
  Settings,
  Mail,
  Info,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { Checkbox } from "@/components/ui/checkbox";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { Separator } from "@/components/ui/separator";
import { PageHeader } from "@/components/layout/PageHeader";
import { ContentGrid } from "@/components/layout/ContentGrid";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { LoadingState } from "@/components/feedback/LoadingState";
import { SkeletonList } from "@/components/feedback/SkeletonList";

export default function KitchenSinkPage() {
  const [switchChecked, setSwitchChecked] = useState(false);
  const [checkboxChecked, setCheckboxChecked] = useState(false);

  return (
    <div className="space-y-10">
      <PageHeader
        title="Kitchen Sink"
        description="Visual testing page for all design system primitives"
      />

      {/* Buttons */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Buttons</h2>
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="default">Default</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="outline">Outline</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="destructive">Destructive</Button>
          <Button variant="link">Link</Button>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button size="xs">Extra Small</Button>
          <Button size="sm">Small</Button>
          <Button size="default">Default</Button>
          <Button size="lg">Large</Button>
          <Button size="icon">
            <Plus className="size-4" />
          </Button>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button disabled>Disabled</Button>
          <Button>
            <Mail className="size-4" data-icon="inline-start" />
            With Icon
          </Button>
        </div>
      </section>

      <Separator />

      {/* Input & Textarea */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Input & Textarea</h2>
        <div className="grid max-w-md gap-4">
          <div className="space-y-2">
            <Label htmlFor="demo-input">Email</Label>
            <Input id="demo-input" type="email" placeholder="you@example.com" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="demo-textarea">Message</Label>
            <Textarea
              id="demo-textarea"
              placeholder="Type your message here..."
              rows={3}
            />
          </div>
        </div>
      </section>

      <Separator />

      {/* Select */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Select</h2>
        <Select defaultValue="apple">
          <SelectTrigger className="w-48">
            <SelectValue placeholder="Select a fruit" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="apple">Apple</SelectItem>
            <SelectItem value="banana">Banana</SelectItem>
            <SelectItem value="cherry">Cherry</SelectItem>
            <SelectItem value="grape">Grape</SelectItem>
          </SelectContent>
        </Select>
      </section>

      <Separator />

      {/* Dialog */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Dialog</h2>
        <Dialog>
          <DialogTrigger render={<Button variant="outline" />}>
            Open Dialog
          </DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Dialog Title</DialogTitle>
              <DialogDescription>
                This is a dialog description. It can contain information about
                what action will be performed.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter showCloseButton>
              <Button>Confirm</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </section>

      <Separator />

      {/* Tabs */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Tabs</h2>
        <Tabs defaultValue="tab1">
          <TabsList>
            <TabsTrigger value="tab1">Account</TabsTrigger>
            <TabsTrigger value="tab2">Password</TabsTrigger>
            <TabsTrigger value="tab3">Settings</TabsTrigger>
          </TabsList>
          <TabsContent value="tab1">
            <p className="mt-2 text-sm text-muted-foreground">
              Account settings content goes here.
            </p>
          </TabsContent>
          <TabsContent value="tab2">
            <p className="mt-2 text-sm text-muted-foreground">
              Password settings content goes here.
            </p>
          </TabsContent>
          <TabsContent value="tab3">
            <p className="mt-2 text-sm text-muted-foreground">
              General settings content goes here.
            </p>
          </TabsContent>
        </Tabs>
      </section>

      <Separator />

      {/* Badge */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Badge</h2>
        <div className="flex flex-wrap items-center gap-3">
          <Badge variant="default">Default</Badge>
          <Badge variant="secondary">Secondary</Badge>
          <Badge variant="destructive">Destructive</Badge>
          <Badge variant="outline">Outline</Badge>
        </div>
      </section>

      <Separator />

      {/* Avatar */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Avatar</h2>
        <div className="flex items-center gap-4">
          <Avatar size="sm">
            <AvatarFallback>SM</AvatarFallback>
          </Avatar>
          <Avatar>
            <AvatarFallback>DF</AvatarFallback>
          </Avatar>
          <Avatar size="lg">
            <AvatarImage src="https://github.com/shadcn.png" alt="User" />
            <AvatarFallback>LG</AvatarFallback>
          </Avatar>
        </div>
      </section>

      <Separator />

      {/* Card */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Card</h2>
        <ContentGrid columns={3}>
          <Card>
            <CardHeader>
              <CardTitle>Card Title</CardTitle>
              <CardDescription>Card description goes here.</CardDescription>
            </CardHeader>
            <CardContent>
              <p>Card content with some text.</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Stats Card</CardTitle>
              <CardDescription>Monthly overview</CardDescription>
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold">1,234</p>
              <p className="text-xs text-muted-foreground">+12% from last month</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Action Card</CardTitle>
              <CardDescription>With a button</CardDescription>
            </CardHeader>
            <CardContent>
              <Button size="sm">Take Action</Button>
            </CardContent>
          </Card>
        </ContentGrid>
      </section>

      <Separator />

      {/* Switch & Checkbox */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Switch & Checkbox</h2>
        <div className="flex flex-col gap-4">
          <div className="flex items-center gap-3">
            <Switch
              checked={switchChecked}
              onCheckedChange={setSwitchChecked}
              id="demo-switch"
            />
            <Label htmlFor="demo-switch">
              Notifications {switchChecked ? "on" : "off"}
            </Label>
          </div>
          <div className="flex items-center gap-3">
            <Checkbox
              checked={checkboxChecked}
              onCheckedChange={setCheckboxChecked}
              id="demo-checkbox"
            />
            <Label htmlFor="demo-checkbox">Accept terms and conditions</Label>
          </div>
        </div>
      </section>

      <Separator />

      {/* Skeleton */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Skeleton</h2>
        <div className="space-y-3">
          <div className="flex items-center gap-3">
            <Skeleton className="size-10 rounded-full" />
            <div className="space-y-2">
              <Skeleton className="h-4 w-48" />
              <Skeleton className="h-3 w-32" />
            </div>
          </div>
        </div>
      </section>

      <Separator />

      {/* Tooltip */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Tooltip</h2>
        <div className="flex gap-3">
          <Tooltip>
            <TooltipTrigger render={<Button variant="outline" />}>
              <Info className="size-4" />
              Hover me
            </TooltipTrigger>
            <TooltipContent>
              <p>This is a tooltip</p>
            </TooltipContent>
          </Tooltip>
          <Tooltip>
            <TooltipTrigger render={<Button variant="ghost" size="icon" />}>
              <Settings className="size-4" />
            </TooltipTrigger>
            <TooltipContent side="bottom">
              <p>Settings</p>
            </TooltipContent>
          </Tooltip>
        </div>
      </section>

      <Separator />

      {/* Feedback components */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Feedback States</h2>
        <ContentGrid columns={2}>
          <Card>
            <CardHeader>
              <CardTitle>Empty State</CardTitle>
            </CardHeader>
            <CardContent>
              <EmptyState
                icon={<Mail className="size-5" />}
                title="No messages yet"
                description="Start a conversation to see messages here."
                action={{
                  label: "New message",
                  onClick: () => {},
                }}
              />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Error State</CardTitle>
            </CardHeader>
            <CardContent>
              <ErrorState
                message="Failed to load conversations."
                onRetry={() => {}}
              />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Loading State (Spinner)</CardTitle>
            </CardHeader>
            <CardContent>
              <LoadingState message="Loading data..." />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Skeleton List</CardTitle>
            </CardHeader>
            <CardContent>
              <SkeletonList count={3} />
            </CardContent>
          </Card>
        </ContentGrid>
      </section>
    </div>
  );
}
