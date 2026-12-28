import sys, math
sys.path.insert(0,"/work/cena")
import kit
from kit import *

def trofeu():
    cil(0,0,0,.5,.16,"petroleo"); cil(0,0,.15,.36,.12,"petroleo2"); cil(0,0,.26,.12,.4,"dourado")
    cil(0,0,.6,.22,.9,"dourado",.62,b=.06); anel(0,0,1.5,.6,.05,"dourado")
    for s in (-1,1): tubo([(s*.5,0,1.35),(s*.95,0,1.3),(s*.85,0,.95),(s*.36,0,.85)],.065,"dourado")
    pts=[((.24 if i%2==0 else .1)*math.sin(i*math.pi/5),(.24 if i%2==0 else .1)*math.cos(i*math.pi/5)) for i in range(10)]
    prisma(pts,.08,"branco",0,-.44,1.12,rx=math.pi/2-.2,b=.02)
def fogo():
    def g(k): return [(0,1.5*k),(.32*k,1.0*k),(.42*k,.55*k),(.6*k,.72*k),(.66*k,.2*k),(.42*k,-.3*k),(0,-.45*k),(-.42*k,-.3*k),(-.66*k,.2*k),(-.5*k,.65*k),(-.3*k,.95*k)]
    for k,c,y,e in ((1,"#ff6a2b",0,.42),(.66,"amarelo",-.14,.4),(.34,"creme",-.28,.38)): prisma(g(k),e,mat(c,.4,1.5,dia=.35),0,y+.2,.55-(1-k)*.25,rx=math.pi/2,b=.14)
def serra():
    prisma([(-1.5,0),(1.5,0),(.75,1.0),(.3,1.5),(-.1,1.15),(-.6,1.9),(-1.1,.9)],.5,"verde",0,.3,0,rx=math.pi/2,b=.12)
    prisma([(-1.1,0),(1.6,0),(.95,.8),(.45,1.0),(-.3,.55)],.4,"mato",0,-.15,0,rx=math.pi/2,b=.12)
    bandeira(x=-.6,y=.05,z=1.8,h=.9,tam=.6)
def livros():
    for i,(c,f,g) in enumerate((("azul","amarelo",.1),("coral","branco",-.12),("amarelo","azul2",.06))): livro(z=i*.4,giro=g+math.pi/2,cor=c,faixa=f,e=.38,l=1.25,p=1.75)
def letra():
    livro(giro=math.pi/2-.1,cor="roxo",faixa="amarelo",e=.4,l=1.4,p=1.9); texto("A",0,0,1.16,1.75,"coral",.22,b=.05)
def cad():
    notebook(esc=.8,tela="#2456a6"); 
IC=dict(itaitinga=(serra,1.15,3.6),transito=(lambda:semaforo3d(aceso="g",poste=.9),1.4,3.4),sinalizacao=(lambda:placa(tipo="curva",h=.75),.95,2.6),portugues=(letra,.95,3.4),logica=(lambda:dado(giro=.5,cor="coral",esc=1.6),.62,3.0),
 informatica=(cad,.62,2.9),guarda=(lambda:escudo(),1.05,3.1),direito=(lambda:balanca(),.9,3.1),padrao=(livros,.6,3.1),trofeu=(trofeu,.85,3.0),fogo=(fogo,.95,3.0),
 medalha=(lambda:escudo(cor="verde",borda="amarelo",simbolo="ok"),1.05,3.1))
def luzes():
    ceu("#ffffff","#ffffff",1.0); sol((48,0,-38),3.3)
if __name__=="__main__":
    import os; os.makedirs("saida",exist_ok=True)
    for n,(f,cz,l) in IC.items():
        if len(sys.argv)>1 and n not in sys.argv[1].split(","): continue
        kit.NOITE=False; kit.limpa(); luzes(); f()
        camera((1.3,-7,cz+1.9),(0,0,cz),36*7.2/l/1.0*.98)
        imagem(f"saida/icone-{n}.png",320,320,64,True); print("FEITO",n,flush=True)
    for n in "rag":
        if len(sys.argv)>1 and "semaforo" not in sys.argv[1]: continue
        kit.limpa(); luzes(); kit._caixa_do_semaforo(0,0,n)
        camera((.75,-5,1.25),(0,-.05,.66),86,0,0); imagem(f"saida/semaforo-{n}.png",300,560,64,True); print("FEITO sem",n,flush=True)
