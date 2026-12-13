import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

const buttonVariants = cva("button", {
  variants: {
    variant: { default: "button-default", secondary: "button-secondary", ghost: "button-ghost", danger: "button-danger" },
  },
  defaultVariants: { variant: "default" },
});

export function Button({ asChild = false, variant, className, ...props }: ComponentProps<"button"> & {
  asChild?: boolean; variant?: "default" | "secondary" | "ghost" | "danger";
}) {
  const Component = asChild ? Slot : "button";
  return <Component className={cn(buttonVariants({ variant }), className)} {...props} />;
}
