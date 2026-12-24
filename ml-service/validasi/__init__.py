"""Validasi Noah AI pada studi kasus Ciliwung-Manggarai (EL4060)."""

import os

# Data latihnya kecil (sekitar 1.300 baris). Banyak thread OpenMP justru membuat
# satu fit dari 0,2 detik menjadi puluhan detik di laptop, jadi dibatasi satu.
os.environ.setdefault("OMP_NUM_THREADS", "1")
