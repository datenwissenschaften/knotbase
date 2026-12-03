import * as React from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { Card as FlowbiteCard } from 'flowbite-react';
import { cn } from "@/lib/utils";

const cardVariants = cva(
    [
        'rounded-xl border border-slate-200 bg-white text-slate-900 shadow-sm transition-all dark:border-slate-700 dark:bg-slate-800 dark:text-white',
    ],
    {
        variants: {
            variant: {
                default: 'shadow-sm',
                elevated: 'shadow-lg',
                flat: 'shadow-none',
                interactive: [
                    'shadow-sm hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-md dark:hover:border-indigo-600',
                    'cursor-pointer',
                ],
                primary: 'border-indigo-200 shadow-md dark:border-indigo-800',
                secondary: 'border-cyan-200 shadow-md dark:border-cyan-800',
            },
            padding: {
                none: 'p-0',
                sm: 'p-3',
                default: 'p-5',
                lg: 'p-8',
            },
        },
        defaultVariants: {
            variant: 'default',
            padding: 'default',
        },
    }
);

export interface CardProps
    extends React.HTMLAttributes<HTMLDivElement>,
        VariantProps<typeof cardVariants> {}

const Card = React.forwardRef<HTMLDivElement, CardProps>(
    ({ className, variant, padding, ...props }, ref) => (
        <FlowbiteCard ref={ref} className={cn(cardVariants({ variant, padding, className }))} {...props} />
    )
);
Card.displayName = 'Card';

const CardHeader = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
    ({ className, ...props }, ref) => (
        <div ref={ref} className={cn('flex flex-col space-y-1.5 pb-4', className)} {...props} />
    )
);
CardHeader.displayName = 'CardHeader';

const CardTitle = React.forwardRef<HTMLParagraphElement, React.HTMLAttributes<HTMLHeadingElement>>(
    ({ className, ...props }, ref) => (
        <h3
            ref={ref}
            className={cn('text-xl font-semibold tracking-tight leading-none', className)}
            {...props}
        />
    )
);
CardTitle.displayName = 'CardTitle';

const CardDescription = React.forwardRef<
    HTMLParagraphElement,
    React.HTMLAttributes<HTMLParagraphElement>
>(({ className, ...props }, ref) => (
    <p
        ref={ref}
        className={cn('text-sm text-gray-600 dark:text-gray-400 font-medium', className)}
        {...props}
    />
));
CardDescription.displayName = 'CardDescription';

const CardContent = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
    ({ className, ...props }, ref) => <div ref={ref} className={cn('', className)} {...props} />
);
CardContent.displayName = 'CardContent';

const CardFooter = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
    ({ className, ...props }, ref) => (
        <div
            ref={ref}
            className={cn(
                'flex items-center border-t border-slate-200 pt-4 dark:border-slate-700',
                className
            )}
            {...props}
        />
    )
);
CardFooter.displayName = 'CardFooter';

export { Card, CardHeader, CardFooter, CardTitle, CardDescription, CardContent, cardVariants };
