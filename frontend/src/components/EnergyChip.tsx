import React from 'react';
import { energyText } from '../config/format';
import type { ApexState } from '../types/telemetry';

/** interface/energia-e-pneus-ao-vivo: energia virtual junto do combustível; sem ela no carro, nada aparece. */
export const EnergyChip: React.FC<{ state: ApexState | null; className?: string }> = ({ state, className = '' }) => {
  const text = energyText(state);
  if (!text) return null;
  return (
    <span
      data-energy
      className={`tabular font-semibold ${className}`}
      title="Energia virtual: quanto resta e para quantas voltas ela dá"
    >
      Energia <strong>{text}</strong>
    </span>
  );
};
