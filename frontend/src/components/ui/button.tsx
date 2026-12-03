'use client';

import * as React from 'react';
import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import { Button as FlowbiteButton } from 'flowbite-react';
import { cn } from "@/lib/utils";
import { Loader2 } from 'lucide-react';

const buttonVariants = cva(
    [
        'inline-flex items-center justify-center gap-2',
        'rounded-lg font-medium transition-colors',
        'focus:outline-none focus:ring-4 focus:ring-indigo-200 dark:focus:ring-indigo-900',
        'disabled:cursor-not-allowed disabled:opacity-60',
    ],
    {
        variants: {
            variant: {
                default: [
                    'border border-slate-300 bg-white text-slate-700 shadow-sm hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700',
                ],
                primary: [
                    'bg-indigo-600 text-white shadow-sm hover:bg-indigo-700 dark:bg-indigo-500 dark:hover:bg-indigo-600',
                ],
                secondary: [
                    'bg-cyan-600 text-white shadow-sm hover:bg-cyan-700 dark:bg-cyan-500 dark:hover:bg-cyan-600',
                ],
                accent: [
                    'bg-indigo-50 text-indigo-700 shadow-sm hover:bg-indigo-100 dark:bg-indigo-950 dark:text-indigo-200 dark:hover:bg-indigo-900',
                ],
                danger: [
                    'bg-red-600 text-white shadow-sm hover:bg-red-700 dark:bg-red-500 dark:hover:bg-red-600',
                ],
                success: [
                    'bg-green-600 text-white shadow-sm hover:bg-green-700 dark:bg-green-500 dark:hover:bg-green-600',
                ],
                outline: [
                    'border border-slate-300 bg-transparent text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:text-slate-100 dark:hover:bg-slate-800',
                ],
                ghost: [
                    'border-transparent bg-transparent text-slate-600 shadow-none hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800',
                ],
                link: [
                    'border-transparent bg-transparent text-indigo-600 shadow-none underline-offset-4 hover:underline dark:text-indigo-400',
                ],
            },
            size: {
                sm: 'h-9 px-3 py-1 text-sm',
                default: 'h-10 px-4 py-2 text-sm',
                lg: 'h-11 px-5 py-2.5 text-base',
                xl: 'h-12 px-6 py-3 text-base',
                icon: 'h-10 w-10 p-0',
            },
        },
        defaultVariants: {
            variant: 'default',
            size: 'default',
        },
    }
);

export interface ButtonProps
    extends React.ButtonHTMLAttributes<HTMLButtonElement>,
        VariantProps<typeof buttonVariants> {
    asChild?: boolean;
    loading?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
    (
        {
            className,
            variant,
            size,
            asChild = false,
            loading = false,
            disabled,
            children,
            ...props
        },
        ref
    ) => {
        const Comp = asChild ? Slot : 'button';
        const isDisabled = disabled || loading;

        if (asChild) {
            return <Comp className={cn(buttonVariants({ variant, size, className }))} ref={ref} {...props}>{children}</Comp>;
        }

        const flowbiteColor = variant === 'primary' ? 'blue' : variant === 'secondary' ? 'cyan' : variant === 'accent' ? 'indigo' : variant === 'danger' ? 'failure' : variant === 'success' ? 'success' : 'gray';
        return (
            <FlowbiteButton
                color={flowbiteColor}
                size={size === 'sm' ? 'sm' : size === 'lg' ? 'lg' : size === 'xl' ? 'xl' : 'sm'}
                outline={variant === 'outline'}
                className={cn(buttonVariants({ variant, size, className }))}
                ref={ref}
                disabled={isDisabled}
                {...props}
            >
                {loading ? (
                    <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        {children}
                    </>
                ) : (
                    children
                )}
            </FlowbiteButton>
        );
    }
);
Button.displayName = 'Button';

export { Button, buttonVariants };
