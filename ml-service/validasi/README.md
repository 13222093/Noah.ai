# Validasi Noah AI

Uji prediksi tinggi muka air (TMA) Manggarai, peta kerentanan genangan, dan shadow mode. Hasilnya tampil di `/operator/validasi`.

| Berkas | Isi |
|---|---|
| `tma.py` | Pembacaan arsip, fitur, sasaran, empat model (persistence, tren, ridge, gbm) |
| `backtest.py` | Uji balik lima blok waktu dengan jeda 12 jam; keluaran `hasil/tma_backtest.json` |
| `peluang.py` | Peluang melewati 750 cm (Siaga 3), interval 80%, dan episode peringatan |
| `hand.py` | HAND dari model elevasi: priority-flood, D8, akumulasi aliran |
| `peta.py` | Peta HAND DKI Jakarta dan ujinya terhadap RW tergenang 1–3 Januari 2020 |
| `ambil.py` | Pengambil tinggi muka air live dari halaman Posko Banjir, satu permintaan tiap 5 menit |
| `shadow.py` | Prakiraan live yang dicatat dalam log berantai hash, tanpa mengirim peringatan |
| `ekspor.py` | Merangkum semuanya ke `lib/ops/validasi/data.json` |

## Menjalankan

```bash
PYTHONPATH=ml-service python -m validasi.backtest
PYTHONPATH=ml-service python -m validasi.ambil --out <tma.csv> --hours 13
PYTHONPATH=ml-service python -m validasi.shadow --live <tma.csv> --log <log.jsonl> --hours 13
PYTHONPATH=ml-service python -m validasi.peta --dem <glo30.npz> --rw <rw.geojson>   # butuh rasterio
PYTHONPATH=ml-service python -m validasi.ekspor
PYTHONPATH=ml-service python -m pytest ml-service/tests/validasi -q
```

## Sumber data

- TMA Januari 2020: arsip Posko Banjir Dinas SDA DKI Jakarta (`ml-service/data/tma_2020.xlsx.csv`).
- TMA live: halaman publik Posko Banjir Dinas SDA, satu permintaan per lima menit.
- Elevasi: Copernicus DEM GLO-30 (ESA). DEM ini merekam permukaan termasuk bangunan.
- RW tergenang: "Data Kejadian Bencana Banjir Tahun 2020", BPBD DKI Jakarta. Poligon RW tidak disertakan karena lisensinya tidak tercantum.

## Batas yang perlu diingat

- Hanya satu bulan arsip dan empat kejadian Siaga 3. Sebagai alarm, model ini belum terbukti lebih baik daripada aturan "muka air sudah 700 cm", dan saat air di atas 750 cm prakiraannya tidak lebih baik daripada menganggap air tetap (`tma.level_rule` dan `tma.high_water` di `data.json`). Ambang peringatan 20% dipilih dari data yang sama.
- Ambang sungai 10 km² pada HAND dipilih setelah membandingkan 1, 5, 10, dan 30 km² pada data yang sama; selisih AUC-nya kecil (0,61–0,64).
- Data 3–6 Januari 2020 kosong. Pembacaan 28 Januari 12.40–13.30 anjlok sekitar 130 cm lalu melompat balik; penyebabnya belum dipastikan dan memicu satu alarm palsu.
