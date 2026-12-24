import { describe, expect, it } from 'vitest';
import en from '@/src/i18n/en';
import id from '@/src/i18n/id';
import { hasSampleData } from './SampleDataNotice';

describe('label data contoh', () => {
  it('muncul di halaman aplikasi asli yang memakai data contoh', () => {
    for (const p of ['/dashboard', '/alerts', '/sensor-data', '/flood-map', '/evacuation']) {
      expect(hasSampleData(p)).toBe(true);
    }
  });

  it('tidak muncul di mode operator, yang punya label sendiri', () => {
    for (const p of ['/operator', '/operator/validasi', '/contact', '/privacy', '/alerts-lain']) {
      expect(hasSampleData(p)).toBe(false);
    }
  });

  it('teksnya tersedia dalam dua bahasa', () => {
    expect(Object.keys(id.sampleData)).toEqual(Object.keys(en.sampleData));
  });
});
