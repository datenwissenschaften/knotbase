'use client';

import * as React from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { Badge as FlowbiteBadge } from 'flowbite-react';
import { cn } from "@/lib/utils";

const badgeVariants = cva(
    [
        'inline-flex items-center rounded-full font-medium transition-colors',
    ],
    {
        variants: {
            variant: {
                default: [
                    'bg-slate-100 text-slate-700 dark:bg-slate-700 dark:text-slate-200',
                ],
                primary: [
                    'bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-300',
                ],
                secondary: [
                    'bg-cyan-100 text-cyan-800 dark:bg-cyan-900 dark:text-cyan-300',
                ],
                accent: [
                    'bg-indigo-100 text-indigo-800 dark:bg-indigo-900 dark:text-indigo-300',
                ],
                danger: [
                    'bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-300',
                ],
                success: [
                    'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-300',
                ],
                outline: 'bg-transparent text-brutal-fg',
            },
            size: {
                sm: 'px-2 py-0.5 text-xs',
                default: 'px-2.5 py-1 text-xs',
                lg: 'px-3 py-1 text-sm',
            },
        },
        defaultVariants: {
            variant: 'default',
            size: 'default',
        },
    }
);

export interface BadgeProps
    extends React.HTMLAttributes<HTMLSpanElement>,
        VariantProps<typeof badgeVariants> {}

const Badge = React.forwardRef<HTMLSpanElement, BadgeProps>(
    ({ className, variant, size, ...props }, ref) => (
        <FlowbiteBadge ref={ref} color="gray" size={size === 'sm' ? 'xs' : 'sm'} className={cn(badgeVariants({ variant, size, className }))} {...props} />
    )
);
Badge.displayName = 'Badge';

export { Badge, badgeVariants };
