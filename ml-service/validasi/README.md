# Validasi Noah AI

Uji prediksi tinggi muka air (TMA) Manggarai, peta kerentanan genangan, dan shadow mode. Hasilnya tampil di `/operator/validasi`.

| Berkas | Isi |
|---|---|
| `tma.py` | Pembacaan arsip, fitur, sasaran, empat model (persistence, tren, ridge, gbm) |
| `backtest.py` | Percobaan pertama: uji balik lima blok waktu pada Januari 2020, jeda 12 jam; keluaran `hasil/tma_backtest.json` |
| `arsip.py` | Pengambil riwayat tinggi muka air 2015–2026 dari halaman grafik Posko Banjir |
| `musim.py` | Uji beberapa musim: pilih model pada 2017/18–2022/23, uji sekali pada Juli 2023–Desember 2026, dan prakiraan untuk layar replay |
| `langsung.py` | Shadow mode untuk model hasil uji akhir |
| `peluang.py` | Peluang melewati 750 cm (Siaga 3), interval 80%, dan episode peringatan |
| `hand.py` | HAND dari model elevasi: priority-flood, D8, akumulasi aliran |
| `peta.py` | Peta HAND DKI Jakarta dan ujinya terhadap RW tergenang 1–3 Januari 2020 serta banjir lain 2018–2020 |
| `ambil.py` | Pengambil tinggi muka air live dari halaman Posko Banjir, satu permintaan tiap 5 menit |
| `shadow.py` | Prakiraan live yang dicatat dalam log berantai hash, tanpa mengirim peringatan |
| `ekspor.py` | Merangkum semuanya ke `lib/ops/validasi/data.json` |

## Menjalankan

```bash
PYTHONPATH=ml-service python -m validasi.backtest
PYTHONPATH=ml-service python -m validasi.arsip --out <arsip>                        # sekitar 45 menit, jangan dipercepat
PYTHONPATH=ml-service python -m validasi.musim --arsip <arsip> --tahap pilih
PYTHONPATH=ml-service python -m validasi.musim --arsip <arsip> --tahap akhir --model gbm --p 0.05
PYTHONPATH=ml-service python -m validasi.musim --arsip <arsip> --tahap replay
PYTHONPATH=ml-service python -m validasi.musim --arsip <arsip> --tahap periksa    # hasil kalau cara menghitungnya diganti
PYTHONPATH=ml-service python -m validasi.langsung --arsip <arsip> --log <log.jsonl> --tma <tma.csv> --hours 10
PYTHONPATH=ml-service python -m validasi.ambil --out <tma.csv> --hours 13
PYTHONPATH=ml-service python -m validasi.shadow --live <tma.csv> --log <log.jsonl> --hours 13
PYTHONPATH=ml-service python -m validasi.peta --dem <glo30.npz> --rw <rw.geojson>   # butuh rasterio
PYTHONPATH=ml-service python -m validasi.ekspor
PYTHONPATH=ml-service python -m pytest ml-service/tests/validasi -q
```

## Sumber data

- TMA Januari 2020: arsip Posko Banjir Dinas SDA DKI Jakarta (`ml-service/data/tma_2020.xlsx.csv`).
- TMA 2015–2026: halaman grafik Posko Banjir Dinas SDA, per pos per bulan. Isinya sama dengan arsip Januari 2020. Cara membacanya ditemukan lewat catatan terbuka RivRetrieve/RivRetrieve#889. Berkas bulanannya tidak disertakan di repo.
- TMA live: halaman publik Posko Banjir Dinas SDA, satu permintaan per lima menit.
- Elevasi: Copernicus DEM GLO-30 (ESA). DEM ini merekam permukaan termasuk bangunan.
- RW tergenang: "Data Kejadian Bencana Banjir" tahun 2018, 2019, dan 2020, BPBD DKI Jakarta. Poligon RW tidak disertakan karena lisensinya tidak tercantum.

## Batas yang perlu diingat

- Pada batas yang ditetapkan sebelum uji akhir (peluang 5%), model hampir sama dengan aturan "muka air sudah 700 cm": 49 berbanding 47 dari 66 kejadian diperingatkan minimal 60 menit, dengan 154 berbanding 145 alarm palsu. Keunggulan model terlihat pada batas yang lebih ketat (`musim.curve`), tetapi perbandingan itu dibaca setelah hasil uji keluar, dan model percobaan pertama sama baiknya di sana (batas 40%: 43 kejadian, 53 alarm palsu).
- Alarm palsu dihitung sejak peringatan padam. Kalau dihitung sejak peringatan mulai, jumlahnya 183 berbanding 152. Dengan cara itu, tahap pemilihan akan mengambil batas 7,5%, dan hasil uji akhirnya 47 berbanding 47 kejadian dengan 133 berbanding 152 alarm palsu (`hasil/musim_periksa.json`).
- Pembersihan lonjakan memakai pembacaan berikutnya, yang belum ada saat live. Alarm palsu live bisa sedikit lebih banyak.
- Uji akhir sudah dipakai sekali. Kalau model atau batasnya diubah, perlu data baru.
- Alat ukur berganti sekitar akhir 2022–2023. Alat lama di Depok dan Katulampa sempat membaca 60–85 cm lebih rendah selama beberapa bulan pada 2024, jadi begitu alat baru mencatat, alat lama tidak dipakai lagi. Kejadian 5 November 2023 kemungkinan gangguan sensor (naik 240 cm dalam satu pembacaan), tetapi tetap dihitung.
- Model percobaan pertama (Januari 2020 saja) meleset 15,2 cm untuk 3 jam pada masa uji akhir, lebih buruk daripada menganggap air tetap (10,1 cm).
- Ambang sungai 10 km² pada HAND dipilih setelah membandingkan 1, 5, 10, dan 30 km² pada data yang sama; selisih AUC-nya kecil (0,61–0,64).
- Data 3–6 Januari 2020 kosong. Pembacaan 28 Januari 12.40–13.30 anjlok sekitar 130 cm lalu melompat balik; penyebabnya belum dipastikan dan memicu satu alarm palsu.
