import * as React from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from "@/lib/utils";

const textareaVariants = cva(
    [
        'flex min-h-[100px] w-full',
        'rounded-lg border border-slate-300 bg-white text-slate-900 shadow-sm',
        'font-normal dark:border-slate-600 dark:bg-slate-700 dark:text-white',
        'placeholder:text-gray-400 dark:placeholder:text-gray-500 placeholder:font-normal',
        'transition-all duration-150',
        'focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200 dark:focus:border-indigo-400 dark:focus:ring-indigo-900',
        'disabled:cursor-not-allowed disabled:opacity-60 disabled:bg-slate-100 dark:disabled:bg-slate-800',
        'resize-none',
    ],
    {
        variants: {
            variant: {
                default: '',
                error: 'border-red-500 focus:border-red-500 focus:ring-red-200',
                success: 'border-green-500 focus:border-green-500 focus:ring-green-200',
            },
            size: {
                sm: 'px-3 py-2 text-sm',
                default: 'px-4 py-3 text-base',
                lg: 'px-5 py-4 text-lg',
            },
        },
        defaultVariants: {
            variant: 'default',
            size: 'default',
        },
    }
);

export interface TextareaProps
    extends Omit<React.TextareaHTMLAttributes<HTMLTextAreaElement>, 'size'>,
        VariantProps<typeof textareaVariants> {}

const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
    ({ className, variant, size, ...props }, ref) => {
        return (
            <textarea
                className={cn(textareaVariants({ variant, size, className }))}
                ref={ref}
                {...props}
            />
        );
    }
);
Textarea.displayName = 'Textarea';

export { Textarea, textareaVariants };
