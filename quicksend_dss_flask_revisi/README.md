# QuickSend DSS Flask Dashboard Revisi

Dashboard ini dibuat untuk kasus 3 Last Mile Delivery Optimization PT QuickSend Indonesia.

## Isi dashboard

1. Dashboard KPI utama.
2. CLO1 Identifikasi Permasalahan.
3. CLO2 Formulasi Model Matematika CVRP.
4. What-if Analysis.
5. Simulator rekomendasi skenario.
6. CLO3 Rekomendasi Strategis.
7. Data operasional dan ringkasan depot.

## Cara menjalankan di laptop / VS Code

Buka terminal di folder `quicksend_dss_flask_revisi`, lalu jalankan:

```cmd
python -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
python app.py
```

Buka browser:

```text
http://127.0.0.1:5000
```

## Cara share beda WiFi dengan ngrok

Terminal 1 untuk Flask:

```cmd
python app.py
```

Terminal 2 untuk ngrok:

```cmd
venv\Scripts\python.exe share_ngrok.py
```

Kalau muncul error authtoken, masukkan token ngrok dengan cara:

```cmd
venv\Scripts\python.exe -c "from pyngrok import ngrok; ngrok.set_auth_token('TOKEN_KAMU')"
```

Lalu jalankan ulang:

```cmd
venv\Scripts\python.exe share_ngrok.py
```

Pakai link yang muncul, misalnya:

```text
https://xxxxx.ngrok-free.app
```

Catatan: Terminal Flask dan terminal ngrok harus tetap menyala. Kalau ditutup, link akan offline.
