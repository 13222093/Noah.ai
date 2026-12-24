import type { Metadata } from 'next';
import { ValidasiView } from '@/components/operator/validasi/ValidasiView';

export const metadata: Metadata = {
  title: 'Validasi · Operator | Noah AI',
};

export default function ValidasiPage() {
  return <ValidasiView />;
}
