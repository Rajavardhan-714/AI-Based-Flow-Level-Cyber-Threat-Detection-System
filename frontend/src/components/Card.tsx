import React from 'react';

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode;
  className?: string;
  innerClassName?: string;
  as?: 'div' | 'section' | 'article';
}

export const Card: React.FC<CardProps> = ({
  children,
  className = '',
  innerClassName = '',
  as: Component = 'div',
  ...rest
}) => {
  return (
    <Component
      className={`p-1 bg-surface-tray border border-hairline rounded-xl ${className}`}
      data-testid="card-outer-tray"
      {...rest}
    >
      <div
        className={`bg-surface border border-hairline rounded-lg shadow-card p-6 ${innerClassName}`}
        data-testid="card-inner-card"
        style={{
          boxShadow:
            '0 1px 2px rgba(29,35,48,0.04), 0 8px 24px rgba(29,35,48,0.06), inset 0 1px 0 rgba(255,255,255,0.9)',
        }}
      >
        {children}
      </div>
    </Component>
  );
};

