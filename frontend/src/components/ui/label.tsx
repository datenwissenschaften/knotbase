import * as React from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from "@/lib/utils";

const labelVariants = cva(
    [
        'text-sm font-medium text-slate-700 dark:text-slate-200',
        'peer-disabled:cursor-not-allowed peer-disabled:opacity-70',
    ],
    {
        variants: {
            variant: {
                default: '',
                error: 'text-red-600 dark:text-red-400',
                success: 'text-green-600 dark:text-green-400',
                muted: 'text-slate-500 dark:text-slate-400',
            },
        },
        defaultVariants: {
            variant: 'default',
        },
    }
);

export interface LabelProps
    extends React.LabelHTMLAttributes<HTMLLabelElement>,
        VariantProps<typeof labelVariants> {}

const Label = React.forwardRef<HTMLLabelElement, LabelProps>(
    ({ className, variant, ...props }, ref) => (
        <label ref={ref} className={cn(labelVariants({ variant, className }))} {...props} />
    )
);
Label.displayName = 'Label';

export { Label, labelVariants };
