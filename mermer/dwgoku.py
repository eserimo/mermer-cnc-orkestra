"""AutoCAD 2018 (AC1032) DWG okuyucu, ek program gerekmez: çizgi, yay, çoklu çizgi, yazı, ölçü, katman.

Mimarın ölçülü planı yalnız DWG'dedir (DXF'ler kesim listesi). Kullanım: python -m mermer.dwgoku <dosya.dwg>"""
import struct,math
def ac(d,i,boy):
    o=bytearray(); g=[i]
    def b(): v=d[g[0]]; g[0]+=1; return v
    def lit():
        lo=b()
        if 1<=lo<=15: return lo+3,0
        if lo==0:
            t=15; lo=b()
            while lo==0: t+=255; lo=b()
            return t+lo+3,0
        return 0,lo
    def iki(): f=b(); return (f>>2)|(b()<<6), f&3
    def uzun():
        t=0; v=b()
        while v==0: t+=255; v=b()
        return t+v
    n,op=lit(); o+=d[g[0]:g[0]+n]; g[0]+=n
    while True:
        if op==0: op=b()
        if op>=0x40:
            c=((op&0xF0)>>4)-1; o2=b(); of=(o2<<2)|((op&0x0C)>>2); l=op&3
        elif op>=0x21: c=op-0x1E; of,l=iki()
        elif op==0x20: c=uzun()+0x21; of,l=iki()
        elif op>=0x12: c=(op&15)+2; of,l=iki(); of+=0x3FFF
        elif op==0x10: c=uzun()+9; of,l=iki(); of+=0x3FFF
        elif op==0x11: break
        else: raise ValueError(hex(op))
        if l: op=0
        else: l,op=lit()
        p=len(o)-of-1
        for k in range(c): o.append(o[p+k])
        o+=d[g[0]:g[0]+l]; g[0]+=l
        if boy and len(o)>=boy and op==0x11: break
    return bytes(o)
def bolumler(d):
    h=bytearray(d[0x80:0x80+0x6C]); s=1
    for i in range(len(h)): s=(s*0x343fd+0x269ec3)&0xffffffff; h[i]^=(s>>16)&255
    assert h[:11]==b'AcFssFcAJMB',bytes(h[:12])
    pid,=struct.unpack('<I',h[0x50:0x54]); pad,=struct.unpack('<Q',h[0x54:0x5C]); sid,=struct.unpack('<I',h[0x5C:0x60])
    def sis(a): t,ds,cs,ct,_=struct.unpack('<5I',d[a:a+20]); return ac(d,a+20,ds)[:ds]
    m=sis(pad+0x100); i=0; adr=0x100; sayfa={}
    while i+8<=len(m):
        n,z=struct.unpack('<iI',m[i:i+8]); i+=8
        if n<0: i+=16
        else: sayfa[n]=adr
        adr+=z
    m=sis(sayfa[sid]); nd,=struct.unpack('<I',m[:4]); i=20; out={}
    for _ in range(nd):
        boy,pc,mx,_,cmp,_,enc=struct.unpack('<Q6I',m[i:i+32]); ad=m[i+32:i+96].split(b'\0')[0].decode(); i+=96
        buf=bytearray(boy)
        for _ in range(pc):
            pn,_,so=struct.unpack('<iIQ',m[i:i+16]); i+=16
            if pn not in sayfa: continue
            a=sayfa[pn]; mask=0x4164536b^a; H=[v^mask for v in struct.unpack('<8I',d[a:a+32])]
            v=ac(d,a+32,mx) if cmp==2 else d[a+32:a+32+H[2]]
            v=v[:max(0,boy-so)][:mx]; buf[so:so+len(v)]=v
        out[ad]=bytes(buf)
    return out
class Bit:
    def __init__(s,d,p,son=None): s.v=d; s.p=p; s.son=son
    def B(s): r=(s.v[s.p>>3]>>(7-(s.p&7)))&1; s.p+=1; return r
    def n(s,k):
        r=0
        for _ in range(k): r=r*2+s.B()
        return r
    def BB(s): return s.n(2)
    def RC(s): return s.n(8)
    def by(s,k): return bytes(s.n(8) for _ in range(k))
    def RS(s): return struct.unpack('<H',s.by(2))[0]
    def RL(s): return struct.unpack('<I',s.by(4))[0]
    def RD(s): return struct.unpack('<d',s.by(8))[0]
    def BS(s): c=s.BB(); return s.RS() if c==0 else s.RC() if c==1 else 0 if c==2 else 256
    def BL(s): c=s.BB(); return s.RL() if c==0 else s.RC() if c==1 else 0
    def BLL(s): k=s.n(3); return int.from_bytes(s.by(k),'little')
    def BD(s): c=s.BB(); return s.RD() if c==0 else 1.0 if c==1 else 0.0
    def B3(s): return s.BD(),s.BD(),s.BD()
    def DD(s,o):
        c=s.BB()
        if c==0: return o
        if c==3: return s.RD()
        t=bytearray(struct.pack('<d',o))
        if c==1: t[0:4]=s.by(4)
        else: t[4:6]=s.by(2); t[0:4]=s.by(4)
        return struct.unpack('<d',bytes(t))[0]
    def BT(s): return 0.0 if s.B() else s.BD()
    def BE(s): return (0,0,1) if s.B() else s.B3()
    def H(s): c=s.n(4); k=s.n(4); return c,int.from_bytes(s.by(k),'big')
def coz(h,ref): c,v=h; return ref+1 if c==6 else ref-1 if c==8 else ref+v if c==10 else ref-v if c==12 else v
def oku(yol):
    d=open(yol,'rb').read(); assert d[:6]==b'AC1032'
    S=bolumler(d); O=S['AcDb:AcDbObjects']; M=S['AcDb:Handles']; i=0; harita={}
    while True:
        n=(M[i]<<8)|M[i+1]
        if n<=2: break
        j=i+2; e=i+n; hh=ll=0
        while j<e:
            v=k=0
            while True:
                b=M[j]; j+=1; v|=(b&127)<<k; k+=7
                if not b&128: break
            hh+=v; v=k=0
            while True:
                b=M[j]; j+=1
                if b&128: v|=(b&127)<<k; k+=7
                else: v|=(b&63)<<k; break
            ll+=-v if b&64 else v; harita[hh]=ll
        i=e+2
    kat={}; ent=[]; blok={}; hata=[]
    for hh,o in harita.items():
        try:
            z=0;k=0;i=o
            while True:
                w=O[i]|O[i+1]<<8; i+=2; z|=(w&0x7fff)<<k; k+=15
                if not w&0x8000: break
            hs=k=0
            while True:
                b=O[i]; i+=1; hs|=(b&127)<<k; k+=7
                if not b&128: break
            v=O[i:i+z]; r=Bit(v,0); veri=z*8-hs
            c=r.BB(); tip=r.RC() if c==0 else r.RC()+0x1F0 if c==1 else r.RS()
            # yazı akışı
            q=Bit(v,veri-1); st=None
            if q.B():
                e=veri-17; L=Bit(v,e).RS()
                if L&0x8000: e-=16; L=(L&0x7fff)|(Bit(v,e).RS()<<15)
                st=Bit(v,e-L)
            def TV():
                if st is None: return ''
                n=st.BS(); return st.by(2*n).decode('utf-16le','replace')
            if tip not in(1,7,17,18,19,21,22,20,23,24,25,26,44,48,49,51,77,3): continue
            r.H()
            while True:
                n=r.BS()
                if not n: break
                r.H(); r.by(n)
            if tip in(48,49,51):
                nr=r.BL(); r.B(); r.B()
                ad=TV(); (kat if tip==51 else blok)[hh]=ad; continue
            if r.B(): n=r.BLL(); r.p+=n*8
            mod=r.BB(); nr=r.BL(); xd=r.B(); r.B(); renk=r.BS()
            if renk&0x2000: r.BL()
            if renk&0x8000: r.BL()
            r.BD(); lt=r.BB(); ps=r.BB(); mt=r.BB(); r.RC(); r.B();r.B();r.B(); r.BS(); r.RC()
            H=Bit(v,veri); sahip=coz(H.H(),hh) if mod==0 else None
            for _ in range(nr): H.H()
            if not xd: H.H()
            if renk&0x4000 and not renk&0x8000 or renk&0x4000: H.H()
            lay=coz(H.H(),hh); e={'h':hh,'tip':tip,'kat':lay,'mod':mod,'sahip':sahip}
            if tip==19:
                zz=r.B(); x=r.RD(); X=r.DD(x); y=r.RD(); Y=r.DD(y); e.update(t='LINE',a=(x,y),b=(X,Y))
            elif tip in(17,18):
                C=r.B3(); R=r.BD(); r.BT(); ex=r.BE(); e.update(t='ARC' if tip==17 else 'CIRCLE',c=C[:2],r=R,ex=ex[2]); 
                if tip==17: e.update(b0=math.degrees(r.BD()),b1=math.degrees(r.BD()))
            elif tip==77:
                f=r.BS(); f&4 and r.BD(); f&8 and r.BD(); f&2 and r.BD(); f&1 and r.B3(); n=r.BL(); nb=r.BL() if f&16 else 0; f&1024 and r.BL(); f&32 and r.BL()
                P=[(r.RD(),r.RD())]
                for _ in range(n-1): P.append((r.DD(P[-1][0]),r.DD(P[-1][1])))
                e.update(t='PL',p=P,kapali=bool(f&512),bul=[r.BD() for _ in range(nb)])
            elif tip in(1,3):
                f=r.RC(); 0 if f&1 else r.RD(); P=(r.RD(),r.RD()); A=P if f&2 else (r.DD(P[0]),r.DD(P[1])); r.BE(); r.BT(); 0 if f&4 else r.RD(); rot=0 if f&8 else r.RD(); e.update(t='TEXT',p=P,rot=math.degrees(rot),boy=r.RD(),s=TV())
            elif tip==44: P=r.B3(); e.update(t='MTEXT',p=P[:2],s=TV())
            elif tip==7:
                P=r.B3(); e.update(t='INSERT',p=P[:2]); 
            else:
                r.RC(); r.B3(); T=(r.RD(),r.RD()); r.BD(); r.RC(); s=TV(); r.BD(); r.BD(); r.B3(); r.BD(); r.BS(); r.BS(); r.BD(); m=r.BD(); r.B();r.B();r.B(); r.RD(); r.RD()
                e.update(t='DIM',tp=T,s=s,m=m)
                if tip in(21,22): e.update(a=r.B3()[:2],b=r.B3()[:2],l=r.B3()[:2])
            ent.append(e)
        except Exception as x: hata.append((hh,repr(x)))
    for e in ent: e['kat']=kat.get(e['kat'],'?')
    return ent,kat,hata,S
if __name__=='__main__':
    import sys,collections
    for f in sys.argv[1:]:
        E,k,h,_=oku(f); print('\n##',f.split('/')[-1],'hata',len(h),h[:3]); ms=[e for e in E if e['mod']==2]
        print('  katman',list(k.values())); print('  model',dict(collections.Counter((e['kat'],e['t']) for e in ms)))
        print('  yazı',collections.Counter(e['s'] for e in ms if e['t'] in('TEXT','MTEXT') and 'LEICA' not in e['kat'].upper()).most_common(70))
        print('  ölçü',[(round(e['m'],1),e['s']) if e['s'] else round(e['m'],1) for e in ms if e['t']=='DIM'])
