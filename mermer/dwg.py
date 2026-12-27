"""DWG yazma ve okuma.

Yazma: mimarın DWG'sindeki gibi tek çizim (solda ölçülü plan, sağda plakalara dizilmiş final), AutoCAD 2018 biçiminde.
Dönüşümü ücretsiz ODA File Converter yapar; bilgisayarda bir kez kurulması gerekir (opendesign.com).
Okuma: LibreDWG'nin dwg2dxf aracıyla DXF'e çevirip ezdxf ile açar."""
from __future__ import annotations
import glob, os, shutil, subprocess, sys, tempfile

ARA = 1500.0                       # plan ile plakalar arasındaki boşluk (mm)


def oda_yolu() -> str | None:
    """Kurulu ODA File Converter; yoksa None. Yeri farklıysa MERMER_ODA ile verilir."""
    adaylar = [os.environ.get("MERMER_ODA", "")]
    if sys.platform == "darwin":
        adaylar += [os.path.join(k, "ODAFileConverter.app/Contents/MacOS/ODAFileConverter") for k in ("/Applications", os.path.expanduser("~/Applications"))]
    elif sys.platform == "win32":
        for k in {os.environ.get("ProgramW6432"), os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")} - {None}:
            adaylar += sorted(glob.glob(os.path.join(k, "ODA", "ODAFileConverter*", "ODAFileConverter.exe")), reverse=True)
    return next((y for y in adaylar if y and os.path.isfile(y)), None) or shutil.which("ODAFileConverter")


def var() -> bool:
    return oda_yolu() is not None


def birlestir(final_dxf: str, plan_dxf: str | None):
    """Final ile ölçülü planı tek çizimde toplar. Plan yerinde (lazer koordinatında) kalır, plakalar sağına gelir."""
    import ezdxf
    from ezdxf import bbox
    from ezdxf.addons.importer import Importer
    final = ezdxf.readfile(final_dxf)
    if not plan_dxf or not os.path.isfile(plan_dxf):
        return final
    doc = ezdxf.readfile(plan_dxf); msp = doc.modelspace(); p, f = bbox.extents(msp, fast=True), bbox.extents(final.modelspace(), fast=True)
    onceki = {e.dxf.handle for e in msp}; al = Importer(final, doc); al.import_modelspace(); al.finalize()
    for e in msp:
        if e.dxf.handle in onceki: continue
        if e.dxf.layer == "HIDDEN" and e.dxf.color == 256: e.dxf.color = 1      # alın işareti kırmızı kalsın: planda bu katman beyaz
        e.translate(p.extmax.x + ARA - f.extmin.x, p.extmax.y - f.extmax.y, 0)
    return doc


def yaz(final_dxf: str, plan_dxf: str | None, hedef: str) -> str:
    arac = oda_yolu()
    if not arac:
        raise ValueError("DWG için bu bilgisayara ücretsiz ODA File Converter programı kurulmalı")
    with tempfile.TemporaryDirectory(prefix="dwg_") as d:
        gir, cik = os.path.join(d, "gir"), os.path.join(d, "cik"); os.mkdir(gir); os.mkdir(cik)
        birlestir(final_dxf, plan_dxf).saveas(os.path.join(gir, "cizim.dxf"))
        ek = {}
        if sys.platform == "win32":                          # dönüştürücünün penceresi açılmasın
            ek["startupinfo"] = si = subprocess.STARTUPINFO(); si.dwFlags |= subprocess.STARTF_USESHOWWINDOW; si.wShowWindow = subprocess.SW_HIDE
        try:
            r = subprocess.run([arac, gir, cik, "ACAD2018", "DWG", "0", "1", "cizim.dxf"], capture_output=True, text=True, errors="replace", timeout=90, **ek)
        except subprocess.TimeoutExpired:
            raise ValueError("DWG dönüştürücü yanıt vermedi. ODA File Converter'ı bir kez elle açıp kapatın, sonra yeniden deneyin") from None
        except OSError as e:
            raise ValueError(f"DWG dönüştürücü açılamadı: {e.strerror or e}") from None
        cikti = os.path.join(cik, "cizim.dwg")
        with open(cikti, "rb") if os.path.isfile(cikti) else open(os.devnull, "rb") as f: bas = f.read(6)
        if bas != b"AC1032":
            raise ValueError("DWG yazılamadı; DXF dosyasını kullanın. " + (r.stderr or r.stdout or "").strip()[-200:])
        shutil.copyfile(cikti, hedef + ".yeni"); os.replace(hedef + ".yeni", hedef)
    return hedef


def dwg2dxf_yolu():
    return shutil.which("dwg2dxf") or ("/opt/homebrew/bin/dwg2dxf" if os.path.exists("/opt/homebrew/bin/dwg2dxf") else None)


def dxfe_cevir(dwg: str, hedef_dizin: str | None = None) -> str:
    arac = dwg2dxf_yolu()
    if not arac:
        raise RuntimeError("DWG okumak için LibreDWG (dwg2dxf) gerekli: brew install libredwg")
    hedef_dizin = hedef_dizin or tempfile.mkdtemp(prefix="dwg_")
    os.makedirs(hedef_dizin, exist_ok=True)
    cikti = os.path.join(hedef_dizin, os.path.splitext(os.path.basename(dwg))[0] + ".dxf")
    r = subprocess.run([arac, "-y", "-o", cikti, dwg], capture_output=True, text=True, timeout=120)
    if not os.path.exists(cikti):
        raise RuntimeError(f"dwg2dxf başarısız: {r.stderr[-400:]}")
    return cikti
