import React, { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';
import { useFocusTrap } from '../hooks/useFocusTrap';

export interface AlertSheetProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
  closeLabel?: string;
  className?: string;
}

export const AlertSheet: React.FC<AlertSheetProps> = ({
  isOpen,
  onClose,
  title,
  children,
  footer,
  closeLabel = 'Close alert sheet',
  className = '',
}) => {
  const dialogRef = useRef<HTMLDivElement>(null);

  // Initial focus, Tab/Shift+Tab trap, Escape dismissal, focus restoration.
  useFocusTrap(isOpen, dialogRef, onClose);

  // Body scroll lock while the sheet is open.
  useEffect(() => {
    if (!isOpen) return;
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = originalOverflow;
    };
  }, [isOpen]);

  // Nothing is rendered when closed
  if (!isOpen) return null;

  return createPortal(
    <div className="fixed inset-0 z-50 flex flex-col justify-end">
      {/* Scrim backdrop with click-to-close */}
      <div
        className="fixed inset-0 bg-scrim transition-opacity duration-base"
        onClick={onClose}
        aria-hidden="true"
        data-testid="alert-sheet-scrim"
      />

      {/* Sheet Panel */}
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="alert-sheet-title"
        tabIndex={-1}
        className={`relative z-10 w-full max-h-[90vh] bg-surface-sheet backdrop-blur-md border-t border-hairline rounded-t-xl shadow-card overflow-y-auto ${className}`}
      >
        {/* Drag handle visual */}
        <div className="w-full flex justify-center pt-3 pb-1" aria-hidden="true">
          <div className="w-12 h-1.5 rounded-full bg-hairline-strong" />
        </div>

        {/* Header */}
        <div className="flex items-center justify-between px-6 py-3 border-b border-hairline">
          <h2 id="alert-sheet-title" className="font-display font-extrabold text-headline-sm text-ink">
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={closeLabel}
            className="min-w-[44px] min-h-[44px] inline-flex items-center justify-center p-2 rounded text-ink-muted hover:text-ink hover:bg-surface-sunken focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2"
          >
            <X className="w-5 h-5" strokeWidth={1.5} aria-hidden="true" />
          </button>
        </div>

        {/* Content */}
        <div className="px-6 py-4 space-y-4 text-ink font-sans">
          {children}
        </div>

        {/* Footer */}
        {footer && (
          <div className="px-6 py-4 border-t border-hairline bg-surface-tray flex items-center justify-end gap-3">
            {footer}
          </div>
        )}
      </div>
    </div>,
    document.body
  );
};
