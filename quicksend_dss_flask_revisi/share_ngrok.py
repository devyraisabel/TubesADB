from pyngrok import ngrok
import time

public_url = ngrok.connect(5000)
print("Link dashboard publik:")
print(public_url)
print("Ngrok aktif. Jangan tutup terminal ini.")
print("Tekan CTRL + C untuk menghentikan.")

while True:
    time.sleep(1)
