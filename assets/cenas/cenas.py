import sys, math, random, time
sys.path.insert(0, '/work/cena')
import bpy
import kit
from kit import *

SOL_D = "#ffc21f"

def itaitinga():
    """Estrada subindo a serra ate a pedreira."""
    ceu("#ffe6ae" if not kit.NOITE else "#2c6d74", "#ffb92a" if not kit.NOITE else "#0d2238")
    sol((56, 0, -42), 3.6)
    curva = [(1.2,-9),(3.6,-6),(3.4,-3.6),(.4,-2.6),(-3.2,-1.4),(-3.2,1.2),(.2,1.8),(2.6,2.3),(2.6,4.4),(.9,5.4)]
    pts = [bez(curva, i/160) for i in range(161)]
    def base(x, y):
        z = .35*onda(x, y, .22, 3) + .25
        z += 3.9*math.exp(-(((x-2.6)/3.1)**2+((y-9.2)/3.0)**2)**1.15)
        z += 2.5*math.exp(-(((x+3.6)/2.7)**2+((y-11.5)/2.6)**2))
        z += 2.4*math.exp(-(((x-8)/3)**2+((y-12)/3)**2))
        z += .8*rampa(1, 6, y)
        return z
    def na_estrada(t):
        x, y = bez(curva, t); return base(x, y)
    def alt(x, y):
        z = base(x, y)
        d, k = min(((x-a)**2+(y-b)**2, i) for i, (a, b) in enumerate(pts[::4]))
        a, b = pts[::4][k]
        w = 1-rampa(.62, 1.5, math.sqrt(d))
        return z*(1-w)+base(a, b)*w
    def cor(x, y, z):
        k = rampa(-.25, .3, onda(x, y, .3, 8))
        if y > 4: return ("mato", "verde", rampa(2.0, 3.8, z)*.9)
        return ("mato", "verde3", k)
    terreno(alt, cor, -13, 13, -9.5, 17, 200)
    fita(curva, 1.32, "areia2", lambda x,y: alt(x,y), sobe=.03)
    fita(curva, 1.1, "asfalto", lambda x,y: alt(x,y), sobe=.075)
    for i in range(22):
        fita(curva, .07, "creme", lambda x,y: alt(x,y), ds=(i/22+.008, i/22+.028), sobe=.11, n=6)
    # pedreira: bancadas claras em arco na encosta
    rnd = random.Random(7)
    for k in range(5):
        r, z = 2.55-k*.42, .95+k*.62
        for i in range(9-k):
            t = (i+.5)/(9-k)
            a = math.radians(200+140*t)
            caixa(2.65+math.cos(a)*r*1.05, 7.7+math.sin(a)*r*.75, z-.5+rnd.uniform(-.07,.07), 1.0+rnd.uniform(0,.2), .9, 1.05,
                  "pedra" if (i+k)%2 else "pedra2", giro=a+math.pi/2+rnd.uniform(-.12,.12), b=.09)
    for x,y,z,r in ((.5,5.3,1.2,.3),(4.9,5.0,1.2,.34),(1.5,4.8,1.15,.2),(3.9,4.7,1.15,.24)):
        bola(x,y,z,r,"pedra2",sz=.8,sub=2)
    bandeira(x=2.6,y=7.4,z=3.95,cor="vermelho",h=1.3,tam=.85)
    # cidade e igreja
    igreja(x=-3.9,y=3.4,z=alt(-3.9,3.4)-.05,giro=.25,esc=1.05)
    for x,y,g,c,t in ((-5.4,2.6,.3,"creme","coral"),(-2.6,4.7,-.2,"azul_claro","laranja"),(-5.6,4.6,.1,"amarelo","coral"),(-1.3,3.9,.15,"branco","coral"),(-6.6,1.2,.4,"rosa","laranja")):
        casa(x=x,y=y,z=alt(x,y)-.05,giro=g,cor=c,telhado=t,esc=.95)
    rnd = random.Random(4)
    for x,y in ((-5.2,-2.4),(5.2,-.2),(5.9,1.6),(-3.4,-4.2),(-6.9,-.4),(6.6,-2.6),(-4.6,-4.9)):
        carnauba(x=x,y=y,z=alt(x,y)-.05,h=rnd.uniform(1.9,2.7),giro=rnd.uniform(0,6),esc=1.05)
    for x,y in ((-4.4,.2),(1.0,-.3),(4.6,-4.9),(5.0,3.2),(-.6,.2),(-7.2,3),(7.4,.2),(-2.7,-5.4)):
        arbusto(x=x,y=y,z=alt(x,y),esc=rnd.uniform(.9,1.6),cor=rnd.choice(["verde3","verde2"]))
    for x,y in ((-6.4,7.2),(-4.6,7.6),(-1.6,7.4),(6.6,6),(7.6,4.4),(-8,5.6)):
        arvore(x=x,y=y,z=alt(x,y)-.05,cor=rnd.choice(["mato","verde2"]),esc=rnd.uniform(.9,1.25))
    x,y = bez(curva,.33); a=math.atan2(bez(curva,.34)[1]-y,bez(curva,.34)[0]-x)
    carro(x=x,y=y,z=alt(x,y)+.1,giro=a,cor="branco",sirene=True,faixa="azul",esc=.78)
    placa(x=-1.75,y=-3.6,z=alt(-1.75,-3.6),tipo="curva",h=.95,esc=1.05)
    if kit.NOITE:
        poste_luz(x=2.0,y=-4.4,z=alt(2.0,-4.4),h=1.7); luz(2.0,-4.7,2.3,60)
        luz(-3.6,2.2,1.9,40)
    astro(5.2,22,10.6,1.75)
    if not kit.NOITE:
        nuvem(x=-4.6,y=15,z=7.6,esc=1.3)
        nuvem(x=6.4,y=16,z=8.4,esc=1.0)
    return dict(retrato=((.2,-15.2,6.6),(.1,1.4,2.75),46), largo=((0,-15.6,6.2),(.2,1.6,2.6),34), perto=9, longe=30)


def _chao(cor, z=0):
    return caixa(0, 6, z-.4, 90, 70, .4, mat(cor, .95), b=0)

def _calcada(x, y, dx, dy, h=.12):
    return caixa(x, y, 0, dx, dy, h, "calcada", b=.05)

def transito():
    """Cruzamento com semaforo, faixa e cidade."""
    ceu("#d8f1ff" if not kit.NOITE else "#2a5b86", "#58b1ee" if not kit.NOITE else "#0c1b38")
    sol((50, 0, -36), 3.6)
    _chao("mato")
    # ruas: uma vem ate a camera, outra cruza
    caixa(0, 3, 0, 4.4, 60, .03, "asfalto", b=0); caixa(0, .6, 0, 60, 4.0, .031, "asfalto", b=0)
    for s in (-1, 1):
        _calcada(s*8.2, -7.4, 12, 12); _calcada(s*8.2, 14.6, 12, 24)
        for i in range(7):
            caixa(-1.8+i*.6, .6+s*2.75, .03, .36, 1.0, .012, "branco", b=0)
            caixa(s*2.95, -1.05+i*.55, .03, 1.0, .33, .012, "branco", b=0)
    for i in range(9):
        caixa(0, -3.6-i*1.2, .03, .12, .7, .012, "amarelo", b=0); caixa(0, 5-1+i*1.6, .03, .12, .8, .012, "amarelo", b=0)
    for i in range(6):
        for s in (-1, 1): caixa(s*(4.6+i*1.5), .6, .032, .8, .12, .012, "amarelo", b=0)
    p = [(-3.9,5.4,"creme",1.9,4,3,"coral"),(-6.3,5.8,"coral",1.9,6,3,"petroleo2"),(-8.8,5.6,"azul_claro",2.0,3,3,"branco"),(3.9,5.4,"amarelo",1.9,5,3,"petroleo2"),(6.3,5.6,"turquesa",1.9,3,3,"branco"),(8.8,5.9,"creme",2.0,6,3,"coral"),
         (-4.0,10,"azul",2.0,8,3,"branco"),(4.2,10,"rosa",2.0,7,3,"coral"),(-7,11,"creme",2.4,9,4,"petroleo2"),(7.4,11,"laranja",2.4,8,4,"branco")]
    for i,(x,y,cor,dx,an,co,to) in enumerate(p): predio(x=x,y=y,z=.1,cor=cor,dx=dx,dy=1.7,andares=an,colunas=co,topo=to,semente=i+2)
    semaforo3d(x=2.75,y=-2.0,z=.12,aceso="r",poste=2.9,esc=1.25)
    semaforo3d(x=-2.75,y=3.1,z=.12,aceso="g",poste=2.6,esc=.9)
    carro(x=1.05,y=-4.9,z=.03,giro=math.pi/2,cor="vermelho",esc=.98)
    carro(x=-1.15,y=5.6,z=.03,giro=-math.pi/2,cor="amarelo",esc=.95)
    onibus(x=-4.9,y=1.5,z=.03,giro=math.pi,cor="azul",esc=1.02)
    carro(x=4.8,y=-.35,z=.03,giro=0,cor="turquesa",esc=.95)
    placa(x=-2.8,y=-2.2,z=.12,tipo="pare",h=1.5,esc=1.05)
    for x,y in ((-4.4,-2.3),(4.6,-3.4),(-3.3,3.4),(3.4,3.4),(6.2,3.4),(-6.4,3.4),(5.6,-2.2),(-6.2,-2.6)): arvore(x=x,y=y,z=.1,cor="verde2" if x>0 else "mato",esc=.95)
    for x,y in ((-2.75,-5.2),(2.75,-6.4)): poste_luz(x=x,y=y,z=.1,h=2.4)
    if kit.NOITE:
        for x,y in ((-2.6,-5.2),(2.6,-6.4)): luz(x,y-.2,2.5,70)
        luz(0,2,4,120)
        luz(2.6,-3.0,2.6,14,"#ff4436")
    astro(-6.5,34,13.6,2.2)
    if not kit.NOITE: nuvem(x=3.6,y=20,z=11.6,esc=1.5); nuvem(x=-2.5,y=22,z=9.4,esc=1.0)
    return dict(retrato=((3.2,-14.6,7.0),(.1,1.6,2.5),43), largo=((3.0,-15.5,6.2),(.1,1.6,2.3),33), perto=8, longe=30)

def sinalizacao():
    """Rodovia com placas, cones e radar."""
    ceu("#ffe3c4" if not kit.NOITE else "#6b3f63", "#ff9c6b" if not kit.NOITE else "#1c1738")
    sol((55, 0, 38), 3.5)
    curva = [(-2.4,-9),(-.6,-5),(2.6,-1.5),(1.6,3),(.6,7.5),(-3.6,9),(-5,18)]
    pts=[bez(curva,i/60) for i in range(61)]
    def alt(x,y):
        z=.25*onda(x,y,.25,5)+.1+2.2*math.exp(-(((x+7)/3.6)**2+((y-14)/4)**2))+2.8*math.exp(-(((x-6)/4.4)**2+((y-15)/4)**2))+1.2*rampa(4,14,y)
        d=math.sqrt(min((x-a)**2+(y-b)**2 for a,b in pts)); w=1-rampa(1.5,2.9,d)
        return z*(1-w)+(1.0*rampa(4,14,y))*w
    terreno(alt,lambda x,y,z:("areia","laranja",rampa(.4,3,z)*.75) if onda(x,y,.2,1)>-.9 else ("areia","areia",0),-14,14,-9.5,22,170)
    fita(curva,2.9,"areia2",alt,sobe=.03); fita(curva,2.65,"asfalto",alt,sobe=.07)
    for s in (-1,1): fita(curva,.07,"branco",alt,sobe=.11,lado=s*1.2)
    for i in range(17): fita(curva,.1,"amarelo",alt,ds=(i/17+.01,i/17+.036),sobe=.11,n=6)
    # portico
    for x in (-1.7,4.0): caixa(x,2.7,0,.16,.16,3.6,"metal",b=.04)
    caixa(1.15,2.7,3.42,5.9,.16,.16,"metal",b=.04)
    antes=set(bpy.data.objects)
    caixa(0,0,0,2.4,.1,1.15,"verde2",b=.1); caixa(0,-.05,.05,2.28,.04,1.05,"verde",b=.08)
    prisma([(0,-.2),(0,.2),(.3,0)],.05,"branco",.3,-.08,.58,rx=math.pi/2,b=0); caixa(-.2,-.09,.51,1.0,.04,.14,"branco",b=.02)
    grupo(antes,2.45,2.55,2.75)
    antes=set(bpy.data.objects)
    caixa(0,0,0,1.7,.1,1.15,"azul2",b=.1); caixa(0,-.05,.05,1.58,.04,1.05,"azul",b=.08)
    texto("40 km",0,-.1,.58,.42,"branco",.02)
    grupo(antes,-.2,2.55,2.75)
    placa(x=-3.6,y=-3.2,z=alt(-3.6,-3.2),tipo="80",h=1.55,esc=1.3)
    placa(x=3.6,y=-3.6,z=alt(3.6,-3.6),tipo="atencao",h=1.3,esc=1.25)
    placa(x=-3.7,y=2.0,z=alt(-3.7,2),tipo="pedestre",h=1.5,esc=1.05)
    placa(x=5.2,y=.4,z=alt(5.2,.4),tipo="pare",h=1.5,esc=1.05)
    for x,y in ((1.9,-5.2),(2.5,-4.4),(-2.6,-5.6)): cone3d(x=x+.9 if x>0 else x-1.0,y=y,z=alt(x,y)+.02,esc=1.15)
    x,y=bez(curva,.43);a=math.atan2(bez(curva,.44)[1]-y,bez(curva,.44)[0]-x)
    carro(x=x+.62,y=y,z=alt(x,y)+.09,giro=a,cor="azul",esc=.85)
    x,y=bez(curva,.17);a=math.atan2(bez(curva,.18)[1]-y,bez(curva,.18)[0]-x)
    carro(x=x-.55,y=y+.3,z=alt(x,y)+.09,giro=a+math.pi,cor="branco",esc=.9)
    # radar
    cil(-2.9,.2,0,.07,2.3,"metal"); caixa(-2.9,.1,2.2,.5,.42,.4,"petroleo",b=.08); cil(0,0,0,.13,.1,mat("vidro",.1,3),rx=math.pi/2).location=(-2.9,-.14,2.4)
    for i,(x,y) in enumerate(((-5.6,-1.2),(6.4,-1.6),(-6.5,3.6),(7.4,3.4),(-5.4,6.4),(5.0,6.0),(-7.4,-3.4))):
        # mandacaru
        z=alt(x,y); cil(x,y,z,.2,1.7+.2*(i%3),"verde2",.17,b=.15)
        for s in (-1,1): tubo([(x,y,z+.75+.2*s),(x+s*.42,y,z+.8+.2*s),(x+s*.5,y,z+1.35+.2*s)],.12,"verde2")
    for x,y,r in ((-4.6,-4.6,.35),(5.4,-3.2,.4),(4.4,4.4,.3)): bola(x,y,alt(x,y)+.1,r,"areia2",sz=.75,sub=2)
    if kit.NOITE: luz(-.5,-4.0,3.4,90); luz(1.2,1.6,3.0,110); luz(4,-4.6,2.4,40)
    astro(5.4,34,14.5,2.3)
    if not kit.NOITE: nuvem(x=-6,y=22,z=11,esc=1.4)
    return dict(retrato=((.3,-14.2,5.6),(.3,1.4,2.6),42), largo=((.2,-15,5.0),(.5,1.4,2.3),32), perto=8, longe=32)

def portugues():
    """Biblioteca de brinquedo: livro aberto, lapis, letras."""
    ceu("#efe6ff" if not kit.NOITE else "#4b3a86", "#b9a2fa" if not kit.NOITE else "#17123a")
    sol((50, 0, -40), 3.4)
    _chao("#cdb8ff" if not kit.NOITE else "#8f78d6")
    # livro aberto grande
    antes=set(bpy.data.objects)
    caixa(0,0,0,6.6,4.4,.14,"azul2",b=.07)
    for s in (-1,1):
        vs,fs=[],[]
        n=24
        for i in range(n+1):
            t=i/n; x=s*(.02+3.05*t); z=.2+.62*math.sin(math.pi*min(1,t*1.02)**.55)*(1-t*.55)
            vs+=[(x,-2.05,z),(x,2.05,z),(x,-2.05,.12),(x,2.05,.12)]
            if i:
                k=4*i; fs+=[(k-4,k-3,k+1,k),(k-4,k,k+2,k-2),(k-3,k-1,k+3,k+1)]
        fs.append((4*n,4*n+1,4*n+3,4*n+2))
        me=bpy.data.meshes.new("pg"); me.from_pydata(vs,[],fs); o=bpy.data.objects.new("pg",me); bpy.context.collection.objects.link(o)
        kit._poe(o,"creme",False)
        for l in range(8):
            w=2.1 if l%3 else 1.5
            caixa(s*1.75-(2.1-w)/2,1.45-l*.4,.655,w,.1,.02,"roxo" if l==0 else "#b8a9d9",b=.005,ry=s*.16)
    grupo(antes,.2,-1.3,.0,-.12)
    # pilhas de livros
    for i,(c,f,g) in enumerate((("coral","amarelo",.1),("turquesa","branco",-.12),("amarelo","azul",.2),("azul","amarelo",-.05),("rosa","roxo",.12))):
        livro(x=-3.7,y=3.0,z=i*.39,giro=g+math.pi/2,cor=c,faixa=f,e=.38,l=1.5,p=2.4)
    for i,(c,f,g) in enumerate((("azul2","amarelo",-.1),("laranja","branco",.15),("verde","amarelo",-.06))):
        livro(x=3.9,y=2.6,z=i*.42,giro=g+math.pi/2,cor=c,faixa=f,e=.4,l=1.6,p=2.5)
    # letras em pe
    for t,x,y,z,tam,c,g in (("A",-3.7,3.0,2.62,1.7,"coral",.15),("B",3.7,2.6,1.95,1.6,"amarelo",-.2),("C",-.9,4.2,.95,2.0,"turquesa",.1),("?",1.3,3.8,.95,2.0,"laranja",-.1)):
        texto(t,x,y,z,tam,c,.2,giro=g,b=.05)
    for x,y,c,g in ((-5.6,.9,"amarelo",.0),(5.5,.4,"coral",.2)): lapis(x=x,y=y,cor=c,h=2.6,r=.2,giro=g)
    antes=set(bpy.data.objects); lapis(cor="turquesa",h=2.5,r=.16); g=grupo(antes,2.9,-4.6,.17); g.rotation_euler=(0,math.radians(-90),math.radians(28))
    # balao de fala
    antes=set(bpy.data.objects)
    caixa(0,0,0,2.3,.36,1.25,"branco",b=.17); prisma([(-.2,0),(.35,0),(-.35,-.5)],.3,"branco",-.4,.15,.08,rx=math.pi/2,b=.04)
    for i in range(3): bola(-.55+i*.55,-.18,.62,.15,"roxo",sy=.6)
    grupo(antes,.5,6.6,3.6,-.1)
    # ponto, virgula e aspas
    for x,y in ((-2.7,-4.9),(-2.0,-5.3)): bola(x,y,.24,.24,"coral")
    # luminaria
    cil(-6.2,3.6,0,.5,.14,"petroleo"); tubo([(-6.2,3.6,.1),(-6.7,3.6,2.0),(-5.7,3.4,3.7)],.07,"petroleo"); cil(-5.4,3.2,3.1,.75,.75,"amarelo",.25,ry=math.radians(-28)); bola(-5.28,3.15,3.15,.27,mat("#ffe3a1",.3,24,dia=1.4))
    if kit.NOITE: luz(-4.9,2.4,3.0,190); luz(1,-3.6,3.6,120)
    arvore_="ok"
    if not kit.NOITE: nuvem(x=-3.4,y=13,z=7.6,esc=1.1); nuvem(x=5,y=15,z=9.4,esc=1.3)
    else: astro(5.2,30,14.6,2.0)
    return dict(retrato=((.6,-14.6,7.6),(0,.2,1.75),48), largo=((.4,-15,6.6),(0,.6,1.7),35), perto=8, longe=30)

def logica():
    """Solidos, numeros, abaco e escada."""
    ceu("#d9f8ef" if not kit.NOITE else "#1f6670", "#55cfb8" if not kit.NOITE else "#0a2433")
    sol((50, 0, -40), 3.4)
    _chao("#a5e6d6" if not kit.NOITE else "#5bb7a4")
    for i in range(5): caixa(-4.6+i*1.0,2.2,0,1.0,1.7,.55*(i+1),("coral","laranja","amarelo","turquesa","azul")[i],b=.09)
    texto("1",-4.6,2.1,1.12,1.2,"branco",.14,b=.04); texto("2",-3.6,2.1,1.67,1.2,"branco",.14,b=.04); texto("3",-2.6,2.1,2.22,1.2,"branco",.14,b=.04)
    bandeira(x=-.6,y=2.4,z=2.75,cor="vermelho",h=1.7,tam=.95)
    # abaco
    antes=set(bpy.data.objects)
    for x in (-1.5,1.5): caixa(x,0,0,.2,.3,2.6,"madeira2",b=.07)
    caixa(0,0,0,3.4,.7,.2,"madeira2",b=.07); caixa(0,0,2.5,3.4,.32,.2,"madeira2",b=.07)
    for l,(c,n,v) in enumerate((("coral",5,2),("amarelo",4,3),("azul",6,1),("turquesa",3,4))):
        z=.6+l*.5; tubo([(-1.5,0,z),(0,0,z),(1.5,0,z)],.03,"metal")
        for k in range(n): bola(-1.2+k*.27,0,z,.18,c,sx=.72)
        for k in range(v): bola(1.2-k*.27,0,z,.18,c,sx=.72)
    grupo(antes,3.3,2.4,0,-.28,1.1)
    dado(x=-2.5,y=-2.6,z=0,giro=.5,cor="coral",esc=1.7)
    prisma([(-.95,-.75),(.95,-.75),(0,.95)],.8,"amarelo",.7,-2.2,.76,rx=math.pi/2,giro=.25,b=.09)
    bola(2.9,-2.9,.85,.85,"azul"); anel(2.9,-2.9,.85,1.2,.09,"branco",rx=1.1,giro=.4)
    cil(-4.9,-1.8,0,.75,1.5,"turquesa",b=.08); cil(5.4,-.7,0,.95,2.0,"laranja",.0,b=.05)
    for t,x,y,z,c,g in (("+",-.9,-4.6,.55,"branco",.2),("=",1.5,-5.0,.5,"roxo",-.2),("%",5.0,-3.6,.75,"coral",-.3),("x",-4.4,-4.6,.5,"azul2",.25)):
        texto(t,x,y,z,1.7,c,.2,giro=g,b=.05)
    texto("P",-5.3,5.6,1.3,2.5,"roxo",.28,giro=.2,b=.06); texto("Q",5.9,6.6,1.4,2.6,"azul2",.28,giro=-.2,b=.06)
    if kit.NOITE: luz(-1,-4,4.6,240); luz(4,-1,4,120); astro(-4.6,30,14.2,2.0)
    else: nuvem(x=-3,y=14,z=8.6,esc=1.2); nuvem(x=4.4,y=15,z=10,esc=1)
    return dict(retrato=((.8,-14.6,7.0),(.3,.2,1.9),46), largo=((.5,-15,6.2),(.3,.6,1.8),35), perto=8, longe=30)

def informatica():
    """Mesa com notebook, servidores, nuvem e cadeado."""
    ceu("#dfe9ff" if not kit.NOITE else "#2e4a94", "#8fb0fb" if not kit.NOITE else "#0d1536")
    sol((50, 0, -40), 3.3)
    _chao("#b7cbff" if not kit.NOITE else "#6f8ddf")
    notebook(x=-.3,y=-1.2,z=.05,giro=.12,esc=2.05,tela="#2456a6")
    servidor(x=-4.7,y=3.4,h=4.2,giro=.25,esc=1.15); servidor(x=-3.3,y=4.4,h=3.2,giro=.25,esc=1.15)
    servidor(x=5.0,y=4.2,h=3.7,giro=-.3,esc=1.15)
    nuvem(x=1.4,y=6.4,z=5.4,esc=1.75)
    for x,c in ((.5,"amarelo"),(1.4,"coral"),(2.3,"turquesa")):
        for k in range(4): bola(x,5.8,4.0-k*.42,.12,mat(c,.4,4,dia=.4))
    cadeado(x=4.4,y=-1.6,z=0,giro=-.35,esc=1.9)
    antes=set(bpy.data.objects); caixa(0,0,0,.95,1.8,.14,"petroleo",b=.09); caixa(0,0,.13,.83,1.62,.03,mat("turquesa",.3,2,dia=.4),b=.05)
    for i,c in enumerate(("amarelo","coral","branco","azul","amarelo","rosa")): caixa(-.22+(i%2)*.44,.45-(i//2)*.42,.15,.3,.3,.04,c,b=.06)
    grupo(antes,-4.5,-2.7,0,.45,1.25)
    # mouse e fio
    bola(3.0,-4.3,.2,.5,"branco",sx=.75,sy=1.05,sz=.62); caixa(3.0,-4.55,.42,.08,.24,.08,"coral",b=.03); tubo([(3.0,-3.8,.15),(3.3,-3.0,.05),(2.5,-2.4,.05)],.035,"petroleo")
    # pasta e bloco
    antes=set(bpy.data.objects); caixa(-.45,0,0,.8,.14,1.3,"amarelo",b=.06); caixa(0,0,0,1.8,.14,1.1,"amarelo",b=.06); caixa(0,-.12,0,1.8,.1,.9,"laranja",b=.05)
    grupo(antes,-5.5,.6,0,.3,1.1)
    cil(5.9,.9,0,.42,.85,"coral",b=.05); anel(6.38,.9,.45,.25,.07,"coral",rx=math.pi/2)
    if kit.NOITE: luz(-.3,-3.4,3.0,130,"#9fc0ff"); luz(1.6,4,4,160); luz(4.6,-3.4,3,60)
    if kit.NOITE: astro(-5.0,30,15.4,1.8)
    else: nuvem(x=-4.5,y=16,z=10.6,esc=1.0)
    return dict(retrato=((.6,-14.8,6.8),(0,.4,2.0),47), largo=((.4,-15,6.0),(.1,.8,1.95),36), perto=8, longe=30)

def guarda():
    """Base da guarda, viatura, escudo e praca."""
    ceu("#ffe6d8" if not kit.NOITE else "#3b5596", "#8fb4f2" if not kit.NOITE else "#0c1534")
    sol((52, 0, -38), 3.5)
    _chao("mato")
    caixa(0,-1.6,0,60,3.6,.04,"asfalto",b=0)
    for i in range(16): caixa(-14+i*1.9,-1.6,.04,.95,.12,.012,"amarelo",b=0)
    _calcada(0,1.05,60,1.5); caixa(0,5,0,12.5,7,.1,"areia",b=.05); _calcada(0,-4.0,60,1.0)
    # base
    antes=set(bpy.data.objects)
    caixa(0,0,0,6.2,2.6,2.3,"branco",b=.07); caixa(0,0,2.26,6.5,2.9,.24,"azul_guarda",b=.06); caixa(0,-.04,.5,6.24,2.6,.32,"azul_guarda",b=.02)
    caixa(0,-.2,2.45,2.6,2.3,1.1,"branco",b=.07); caixa(0,-.2,3.5,2.8,2.5,.18,"azul_guarda",b=.05)
    caixa(0,-1.3,.02,1.1,.1,1.5,"petroleo",b=.05)
    for s in (-1,1): caixa(s*.26,-1.36,.1,.44,.04,1.3,mat("#ffd98a" if kit.NOITE else "vidro",.15,5),b=.02)
    for x in (-2.5,-1.5,1.5,2.5): caixa(x,-1.3,1.05,.62,.1,.72,mat("#ffd98a" if kit.NOITE else "vidro",.15,6),b=.05)
    caixa(0,-1.75,1.62,2.0,.95,.14,"amarelo",b=.05)
    for s in (-1,1): cil(s*.85,-2.1,0,.07,1.65,"metal")
    texto("GUARDA",0,-1.4,2.98,.62,"azul_guarda",.05,b=.012)
    grupo(antes,.1,5.4,.1,0,1.12)
    for x,c in ((-4.6,"amarelo"),(-5.5,"verde"),(5.0,"azul")): bandeira(x=x,y=3.4,z=.1,cor=c,h=4.1,tam=1.15)
    escudo(x=-3.6,y=-4.6,z=.45,giro=.28,esc=1.12); cil(-3.6,-4.55,0,.85,.42,"calcada",.7,b=.06)
    carro(x=1.7,y=-2.3,z=.04,giro=math.pi-.06,cor="branco",sirene=True,faixa="azul_guarda",esc=1.65)
    for x,y in ((-6.6,4.6),(6.9,4.2),(-7.6,7.6),(7.8,7.2),(-5.0,9.4),(5.2,9.6),(-1.5,10),(2.2,10.2)): arvore(x=x,y=y,z=.05,cor="mato" if x<0 else "verde2",esc=1.45)
    for x in (-2.6,5.4): poste_luz(x=x,y=.9,z=.1,h=2.5)
    for x in (2.6,4.2): arbusto(x=x,y=-4.6,z=.1,esc=1.5)
    for x in (4.9,): cone3d(x=x,y=-3.3,z=.04,esc=1.2)
    if kit.NOITE: luz(-2.6,.4,2.6,90); luz(5.4,.4,2.6,90); luz(-3.2,-6.4,3,70); luz(.1,2.6,2.2,50)
    astro(5.6,34,14.8,2.0)
    if not kit.NOITE: nuvem(x=-4.8,y=20,z=11.4,esc=1.4)
    return dict(retrato=((-.8,-15.4,6.6),(0,1.6,2.5),42), largo=((-.6,-15.8,5.8),(0,1.6,2.3),32), perto=8, longe=32)

def direito():
    """Tribunal com colunas, balanca, malhete e codigos."""
    ceu("#ffe9df" if not kit.NOITE else "#6b3558", "#f49aa6" if not kit.NOITE else "#200f2c")
    sol((50, 0, -40), 3.4)
    _chao("#f6c7b8" if not kit.NOITE else "#b87a86")
    for i in range(5): caixa(0,3.3+i*.34,i*.2,10-i*.7,5.6-i*.68,.21,"pedra" if i%2 else "creme",b=.04)
    caixa(0,5.2,1.0,7.2,2.6,3.0,"creme",b=.05)
    caixa(0,3.85,1.02,1.2,.1,2.1,"madeira2",b=.05); caixa(0,3.8,1.1,.05,.05,1.9,"dourado",b=.01)
    for s in (-1,1): caixa(s*.75,3.84,1.9,.0+.5,.08,1.0,mat("#ffd98a" if kit.NOITE else "vidro",.2,6),b=.04).location.x=s*1.75
    for i in range(6): coluna(x=-3.3+i*1.32,y=3.2,z=1.0,h=3.0,r=.24)
    caixa(0,3.9,4.0,8.0,2.6,.4,"pedra",b=.06)
    prisma([(-4.1,0),(4.1,0),(0,1.6)],2.5,"coral",0,5.15,4.4,rx=math.pi/2,b=.06); prisma([(-3.1,.18),(3.1,.18),(0,1.35)],.1,"creme",0,2.68,4.4,rx=math.pi/2,b=.02)
    cil(0,2.6,4.72,.36,.08,"dourado",rx=math.pi/2)
    balanca(x=-3.0,y=-2.6,z=0,giro=.2,esc=1.75)
    malhete(x=2.4,y=-3.2,z=0,giro=.35,esc=1.45)
    for i,(c,f,g) in enumerate((("azul2","dourado",.1),("coral","dourado",-.12),("verde2","dourado",.06))): livro(x=4.9,y=-.4,z=i*.42,giro=g+math.pi/2,cor=c,faixa=f,e=.4,l=1.5,p=2.1)
    livro(x=-5.1,y=.3,z=0,giro=math.pi/2+.3,cor="petroleo2",faixa="dourado",e=.42,l=1.5,p=2.1)
    for x,y in ((-6.6,4.6),(6.7,4.8),(-7.8,8),(8,8)): pinheiro(x=x,y=y,cor="verde2",esc=2.1)
    for x in (-5.4,5.5): arbusto(x=x,y=2.4,cor="verde",esc=1.7)
    if kit.NOITE: luz(0,1.4,2.6,180); luz(-3,-4.6,3.4,110); luz(3.4,-4.8,3,80)
    astro(-6.4,34,14.8,2.1)
    if not kit.NOITE: nuvem(x=5,y=20,z=12.6,esc=1.4)
    return dict(retrato=((.9,-15.0,6.2),(-.1,1.0,2.6),45), largo=((.6,-15.4,5.6),(0,1.2,2.5),35), perto=8, longe=32)

def padrao():
    """Ilha de estudo: livros, relogio, planta e a bandeira no alto."""
    ceu("#f0fbd8" if not kit.NOITE else "#2f6a55", "#93d58a" if not kit.NOITE else "#0c2a2a")
    sol((50, 0, -40), 3.4)
    _chao("#bfe8a5" if not kit.NOITE else "#74b873")
    # escada de livros ate a bandeira
    pil=[("coral","amarelo"),("azul","branco"),("amarelo","coral"),("turquesa","branco"),("roxo","amarelo"),("laranja","azul"),("azul2","amarelo")]
    for k in range(4):
        for i in range(k*1+1+(k>0)):
            c,f=pil[(i*2+k*3)%7]
            livro(x=-3.0+k*1.95,y=2.0+k*.55,z=i*.44,giro=math.pi/2+(.09 if (i+k)%2 else -.08),cor=c,faixa=f,e=.42,l=1.7,p=2.15)
    bandeira(x=2.85,y=3.7,z=2.2,cor="vermelho",h=2.4,tam=1.25)
    # relogio
    antes=set(bpy.data.objects)
    cil(0,0,0,1.05,.5,"coral",rx=math.pi/2,b=.08).location=(0,0,1.25); cil(0,0,0,.86,.08,"creme",rx=math.pi/2).location=(0,-.26,1.25)
    for a in range(12): caixa(math.sin(a*math.pi/6)*.7,-.31,1.25+math.cos(a*math.pi/6)*.7-.04,.06,.03,.08,"petroleo",b=.01)
    tubo([(0,-.33,1.25),(0,-.33,1.5),(0,-.33,1.8)],.04,"petroleo"); tubo([(0,-.33,1.25),(.18,-.33,1.18),(.36,-.33,1.1)],.05,"petroleo")
    for s in (-1,1): bola(s*.62,0,2.25,.33,"amarelo",sz=.75); tubo([(s*.5,0,.45),(s*.62,0,.2),(s*.72,0,.0)],.09,"amarelo")
    grupo(antes,-3.4,-2.6,0,.25,1.15)
    # caneca com lapis
    cil(3.7,-2.0,0,.72,1.35,"azul",b=.06); anel(4.45,-2.0,.7,.36,.1,"azul",rx=math.pi/2)
    for x,y,c,g in ((3.5,-2.1,"amarelo",.1),(3.95,-1.9,"coral",-.12),(3.65,-1.7,"turquesa",.0)):
        antes=set(bpy.data.objects); lapis(cor=c,h=1.6,r=.13); q=grupo(antes,x,y,.5); q.rotation_euler=(g,-g*1.2,0)
    # caderno e planta
    antes=set(bpy.data.objects); caixa(0,0,0,2.5,1.8,.16,"branco",b=.05); caixa(-1.2,0,-.01,.14,1.8,.2,"coral",b=.04)
    for i in range(5): caixa(.15,.6-i*.3,.16,1.8 if i%2 else 1.4,.07,.015,"azul_claro",b=.005)
    for i,on in enumerate((1,1,0)): pass
    grupo(antes,.5,-3.9,0,-.18,1.1)
    cil(-5.8,.9,0,.5,.8,"laranja",.62,b=.06)
    for a in range(9):
        t=a*.7; tubo([(-5.8,.9,.7),(-5.8+math.cos(t)*.35,.9+math.sin(t)*.35,1.5),(-5.8+math.cos(t)*.85,.9+math.sin(t)*.85,1.75+.12*(a%3))],.09,"verde2")
    for x,y in ((-6.4,6.5),(6.6,5.6),(-3.6,8),(7.8,8.4)): arvore(x=x,y=y,cor="mato",esc=1.7)
    if kit.NOITE: luz(-1,-4,4.6,230); luz(4,-.5,4,110)
    astro(-4.6,32,12.4,2.0)
    if not kit.NOITE: nuvem(x=4.6,y=18,z=11,esc=1.3)
    return dict(retrato=((.8,-14.6,6.8),(-.4,.2,1.95),47), largo=((.5,-15,6.0),(-.2,.6,1.85),36), perto=8, longe=30)

CENAS = dict(itaitinga=itaitinga, transito=transito, sinalizacao=sinalizacao, portugues=portugues, logica=logica,
             informatica=informatica, guarda=guarda, direito=direito, padrao=padrao)

def faz(nome, noite, formatos, saida, amostras=96, esc=1.0, prof=True):
    kit.NOITE = noite
    kit.limpa()
    v = CENAS[nome]()
    suf = "noite" if noite else "dia"
    for f in formatos:
        w, h = dict(retrato=(920, 1080), largo=(1600, 760))[f]
        w, h = int(w*esc), int(h*esc)
        de, para, lente = v[f]
        c = camera(de, para, lente)
        t = time.time()
        imagem(f"{saida}/{nome}-{suf}-{f}.png", w, h, amostras)
        if prof and not noite:
            profundidade(f"{saida}/{nome}-prof-{f}.png", w//2, h//2, v['perto'], v['longe'])
        print("FEITO", nome, suf, f, round(time.time()-t, 1), flush=True)

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("nomes"); p.add_argument("--noite", default="0,1"); p.add_argument("--f", default="retrato,largo")
    p.add_argument("--s", type=int, default=96); p.add_argument("--e", type=float, default=1.0); p.add_argument("--o", default="/work/cena/saida")
    p.add_argument("--semprof", action="store_true")
    a = p.parse_args()
    import os; os.makedirs(a.o, exist_ok=True)
    for n in (CENAS if a.nomes == "todas" else a.nomes.split(",")):
        for k in a.noite.split(","):
            faz(n, k == "1", a.f.split(","), a.o, a.s, a.e, not a.semprof)
