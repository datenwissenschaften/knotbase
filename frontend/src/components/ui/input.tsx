import * as React from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from "@/lib/utils";

const inputVariants = cva(
    [
        'flex w-full',
        'rounded-lg border border-slate-300 bg-white text-slate-900 shadow-sm',
        'font-normal dark:border-slate-600 dark:bg-slate-700 dark:text-white',
        'placeholder:text-gray-400 dark:placeholder:text-gray-500 placeholder:font-normal',
        'transition-all duration-150',
        'focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200 dark:focus:border-indigo-400 dark:focus:ring-indigo-900',
        'disabled:cursor-not-allowed disabled:opacity-60 disabled:bg-slate-100 dark:disabled:bg-slate-800',
    ],
    {
        variants: {
            variant: {
                default: '',
                error: 'border-red-500 focus:border-red-500 focus:ring-red-200',
                success: 'border-green-500 focus:border-green-500 focus:ring-green-200',
            },
            size: {
                sm: 'h-9 px-3 py-1 text-sm',
                default: 'h-11 px-4 py-2 text-base',
                lg: 'h-14 px-5 py-3 text-lg',
            },
        },
        defaultVariants: {
            variant: 'default',
            size: 'default',
        },
    }
);

export interface InputProps
    extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'size'>,
        VariantProps<typeof inputVariants> {}

const Input = React.forwardRef<HTMLInputElement, InputProps>(
    ({ className, variant, size, type, ...props }, ref) => {
        return (
            <input
                type={type}
                className={cn(inputVariants({ variant, size, className }))}
                ref={ref}
                {...props}
            />
        );
    }
);
Input.displayName = 'Input';

export { Input, inputVariants };
