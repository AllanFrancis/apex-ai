import React from 'react';
import { NO_DATA } from '../config/format';

/**
 * interface/sem-dado-com-motivo: o "--" nunca vem sozinho; o motivo fica no `title`
 * e no nome acessível do valor.
 */
export const NoData: React.FC<{ reason: string | null | undefined; text?: string }> = ({ reason, text = NO_DATA }) => (
  <span data-no-data title={reason ?? undefined} aria-label={reason ? `sem dado: ${reason}` : undefined}>
    {text}
  </span>
);

/** Linha visível com o motivo, para tela de toque, onde o `title` não aparece. */
export const NoDataHint: React.FC<{ text: string | null | undefined; className?: string }> = ({ text, className = '' }) =>
  text ? (
    <div data-no-data-hint className={`text-[0.68rem] leading-snug text-app-muted ${className}`}>
      {text}
    </div>
  ) : null;
