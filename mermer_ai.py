"""Mermer AI masaüstü uygulaması. Çalıştır:  .venv/bin/python mermer_ai.py"""
import sys, os, time, webbrowser
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.sunucu import baslat

if __name__ == "__main__":
    port = int(os.environ.get("MERMER_PORT", "0"))
    srv, url = baslat(port)
    if "--sunucu" in sys.argv:          # pencere açmadan (atölyedeki başka bilgisayarlardan tarayıcıyla erişim / test)
        print("Mermer AI sunucusu:", url, flush=True)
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
