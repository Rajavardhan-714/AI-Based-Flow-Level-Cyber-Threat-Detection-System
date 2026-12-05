import React, { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { Info, X } from 'lucide-react';

export interface InfoPopoverProps {
  id: string;
  triggerAriaLabel: string;
  title: string;
  content: React.ReactNode;
  closeLabel?: string;
  className?: string;
}

export const InfoPopover: React.FC<InfoPopoverProps> = ({
  id,
  triggerAriaLabel,
  title,
  content,
  closeLabel = 'Close info popover',
  className = '',
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [panelPos, setPanelPos] = useState({ top: 0, left: 0 });

  // 1. Allow only one popover open at a time
  useEffect(() => {
    const handleOtherOpen = (e: Event) => {
      const custom = e as CustomEvent<{ id: string }>;
      if (custom.detail.id !== id) {
        setIsOpen(false);
      }
    };
    window.addEventListener('sentinel-popover-open', handleOtherOpen);
    return () => window.removeEventListener('sentinel-popover-open', handleOtherOpen);
  }, [id]);

  const openPopover = () => {
    if (triggerRef.current) {
      const rect = triggerRef.current.getBoundingClientRect();
      // Position below or near the trigger
      const top = rect.bottom + window.scrollY + 6;
      const left = Math.max(12, Math.min(rect.left + window.scrollX - 100, window.innerWidth - 320));
      setPanelPos({ top, left });
    }
    setIsOpen(true);
    window.dispatchEvent(new CustomEvent('sentinel-popover-open', { detail: { id } }));
  };

  const closePopover = () => {
    setIsOpen(false);
    triggerRef.current?.focus();
  };

  // 2. Close on outside click and Escape key
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        closePopover();
      }
    };

    const handlePointerDown = (e: MouseEvent | TouchEvent) => {
      const target = e.target as Node;
      if (
        panelRef.current &&
        !panelRef.current.contains(target) &&
        triggerRef.current &&
        !triggerRef.current.contains(target)
      ) {
        closePopover();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    document.addEventListener('mousedown', handlePointerDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      document.removeEventListener('mousedown', handlePointerDown);
    };
  }, [isOpen]);

  // 3. Move focus into the popover so keyboard and screen-reader users land on it.
  useEffect(() => {
    if (isOpen) {
      panelRef.current?.focus();
    }
  }, [isOpen]);

  return (
    <div className={`inline-flex items-center ${className}`}>
      <button
        ref={triggerRef}
        type="button"
        id={`${id}-trigger`}
        aria-expanded={isOpen}
        aria-controls={id}
        aria-haspopup="dialog"
        aria-label={triggerAriaLabel}
        onClick={() => (isOpen ? closePopover() : openPopover())}
        className="min-w-[44px] min-h-[44px] inline-flex items-center justify-center p-2 rounded text-ink-muted hover:text-ink hover:bg-surface-sunken focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 transition-colors select-none"
      >
        <Info className="w-4 h-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
      </button>

      {isOpen &&
        createPortal(
          <div
            ref={panelRef}
            id={id}
            role="dialog"
            aria-modal="false"
            aria-labelledby={`${id}-title`}
            tabIndex={-1}
            style={{
              position: 'absolute',
              top: `${panelPos.top}px`,
              left: `${panelPos.left}px`,
              zIndex: 9999,
            }}
            className="w-72 tablet:w-80 p-4 rounded bg-surface border border-hairline shadow-card text-ink"
          >
            <div className="flex items-start justify-between gap-2 mb-1.5">
              <h4 id={`${id}-title`} className="font-sans font-semibold text-body-md text-ink">
                {title}
              </h4>
              <button
                type="button"
                onClick={closePopover}
                aria-label={closeLabel}
                className="min-w-[32px] min-h-[32px] inline-flex items-center justify-center p-1 rounded text-ink-muted hover:text-ink hover:bg-surface-sunken focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2"
              >
                <X className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
              </button>
            </div>
            <div className="font-sans text-label-md text-ink-muted space-y-1">
              {content}
            </div>
          </div>,
          document.body
        )}
    </div>
  );
};

