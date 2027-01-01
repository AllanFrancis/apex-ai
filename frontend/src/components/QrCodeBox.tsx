import React, { useEffect, useState } from 'react';
import QRCode from 'qrcode';

export const QrCodeBox: React.FC<{
  value: string;
  size?: number;
  label?: string;
}> = ({ value, size = 160, label }) => {
  const [dataUrl, setDataUrl] = useState<string>('');
  const [error, setError] = useState(false);

  useEffect(() => {
    let alive = true;
    setError(false);
    if (!value) {
      setDataUrl('');
      return;
    }
    QRCode.toDataURL(value, {
      width: size,
      margin: 1,
      errorCorrectionLevel: 'M',
      color: { dark: '#0f172a', light: '#ffffff' },
    })
      .then((url) => {
        if (alive) setDataUrl(url);
      })
      .catch(() => {
        if (alive) setError(true);
      });
    return () => {
      alive = false;
    };
  }, [value, size]);

  return (
    <div className="flex flex-col items-center gap-1.5">
      <div
        className="rounded-xl bg-white p-2 border border-slate-200 flex items-center justify-center shadow-sm"
        style={{ width: size + 16, height: size + 16 }}
      >
        {dataUrl ? (
          <img src={dataUrl} alt={label ?? 'QR Code'} width={size} height={size} className="block rounded" />
        ) : error ? (
          <span className="text-[0.6875rem] text-slate-600 text-center px-2">Erro ao gerar QR</span>
        ) : (
          <span className="text-[0.6875rem] text-slate-500">Gerando...</span>
        )}
      </div>
      {label && (
        <span className="text-min leading-tight text-app-muted text-center max-w-[190px]">
          {label}
        </span>
      )}
    </div>
  );
};
