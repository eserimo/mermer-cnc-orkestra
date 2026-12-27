"""Mermer AI masaüstü uygulaması. Çalıştır:  .venv/bin/python mermer_ai.py"""
import sys, os, time, webbrowser
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.sunucu import ag_adresi, baslat

if __name__ == "__main__":
    port = int(os.environ.get("MERMER_PORT") or (8765 if "--sunucu" in sys.argv else 0))      # sunucuda adres sabit, pencerede boş bir kapı
    ag = os.environ.get("MERMER_AG") == "1" and "--sunucu" in sys.argv      # aynı Wi-Fi'deki telefon ve bilgisayarlara anahtarlı adresle açık
    try:
        srv, url = baslat(port, ag)
    except OSError:                     # kapı dolu: boş bir kapıyla aç, adres aşağıda yazar
        srv, url = baslat(0, ag)
    if "--sunucu" in sys.argv:          # pencere açmadan (atölyedeki başka bilgisayarlardan tarayıcıyla erişim / test)
        print("Mermer AI sunucusu:", url, flush=True)
        if ag: print("Telefondan (aynı Wi-Fi):", ag_adresi(srv) or "ağ bulunamadı, bilgisayarı Wi-Fi'ye bağlayın", flush=True)
        while True: time.sleep(3600)
    try:
        import webview
        webview.create_window("Mermer AI — Ölçüden CNC'ye", url, width=1440, height=920, min_size=(1100, 700))
        webview.start()
    except ImportError:
        print("Masaüstü penceresi (pywebview) yok, tarayıcıda açılıyor:", url)
        webbrowser.open(url)
        try:
            while True: time.sleep(3600)
        except KeyboardInterrupt:
            pass
