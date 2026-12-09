"""DWG okuma: LibreDWG'nin dwg2dxf aracıyla DXF'e çevirip ezdxf ile açar."""
from __future__ import annotations
import os, shutil, subprocess, tempfile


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
