"""Pecas em 3D dos cenarios do quiz (Blender como biblioteca, `pip install bpy`).

Estilo unico: maquete de brinquedo, cantos arredondados, sol quente de lado.
"""
import math
import random

import bpy
import bmesh
from mathutils import Vector, noise

NOITE = False
FONTE = None
_mats = {}


def hexa(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1,)


COR = dict(
    amarelo="#ffc21f", petroleo="#1d4552", petroleo2="#2f6b7a", verde="#3d9c78", verde2="#3a9a7c",
    verde3="#8ccf82", verde_escuro="#2a7a68", mato="#66b873", areia="#f0cf98", areia2="#dca965",
    pedra="#f3e6cf", pedra2="#d9c3a0", asfalto="#5a6973", calcada="#d9dcd6", branco="#fbfaf5",
    creme="#fff1d6", vermelho="#e0483c", azul="#3a7bd5", azul2="#2456a6", azul_claro="#8ec7e8",
    azul_guarda="#1e3f7a", laranja="#f28a3c", coral="#f2705e", roxo="#7a5cd0", rosa="#f3a6b5",
    madeira="#b98a5e", madeira2="#8f6340", metal="#b9c4c8", preto="#1c2429", agua="#59b6cf",
    turquesa="#2fae9f", vidro="#a8dcec", dourado="#e9b13a",
)


def mat(cor, rugoso=.62, brilho=0, metal=0, dia=None):
    """Material pela cor. `brilho` acende so a noite; `dia` acende tambem de dia."""
    forca = brilho if NOITE else (dia or 0)
    chave = (cor, rugoso, forca, metal)
    if chave in _mats:
        return _mats[chave]
    m = bpy.data.materials.new(str(chave)[:60])
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    c = hexa(COR.get(cor, cor))
    b.inputs["Base Color"].default_value = c
    b.inputs["Roughness"].default_value = rugoso
    b.inputs["Metallic"].default_value = metal
    if forca:
        b.inputs["Emission Color"].default_value = c
        b.inputs["Emission Strength"].default_value = forca
    _mats[chave] = m
    return m


def _poe(o, m, liso=True):
    o.data.materials.clear()
    o.data.materials.append(m if not isinstance(m, str) else mat(m))
    if liso:
        for p in o.data.polygons:
            p.use_smooth = True
    return o


def _bisel(o, b, n=4):
    if b:
        x = o.modifiers.new("b", "BEVEL")
        x.width = b
        x.segments = n
        x.limit_method = "ANGLE"
        x.angle_limit = math.radians(40)
        w = o.modifiers.new("w", "WEIGHTED_NORMAL")
        w.keep_sharp = False
    return o


def caixa(x, y, z, dx, dy, dz, m, giro=0, b=.05, rx=0, ry=0):
    """Caixa apoiada em z (z e a base)."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + dz / 2), rotation=(rx, ry, giro))
    o = bpy.context.object
    o.scale = (dx, dy, dz)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    _poe(o, m)
    return _bisel(o, min(b, dx * .48, dy * .48, dz * .48))


def cil(x, y, z, r, h, m, r2=None, v=48, b=.03, rx=0, ry=0, giro=0):
    bpy.ops.mesh.primitive_cone_add(vertices=v, radius1=r, radius2=r if r2 is None else r2, depth=h,
                                    location=(x, y, z + h / 2), rotation=(rx, ry, giro))
    o = _poe(bpy.context.object, m)
    return _bisel(o, min(b, r * .45, h * .45), 3)


def bola(x, y, z, r, m, sx=1, sy=1, sz=1, sub=4):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=r, location=(x, y, z))
    o = bpy.context.object
    o.scale = (sx, sy, sz)
    return _poe(o, m)


def anel(x, y, z, r, esp, m, rx=0, ry=0, giro=0):
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=esp, major_segments=64, minor_segments=16,
                                     location=(x, y, z), rotation=(rx, ry, giro))
    return _poe(bpy.context.object, m)


def prisma(pts, h, m, x=0, y=0, z=0, rx=0, ry=0, giro=0, b=.03):
    """Poligono (lista de x,y) extrudado em h."""
    me = bpy.data.meshes.new("p")
    bm = bmesh.new()
    vs = [bm.verts.new((a, c, 0)) for a, c in pts]
    f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    bmesh.ops.translate(bm, vec=(0, 0, h), verts=[e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("p", me)
    bpy.context.collection.objects.link(o)
    o.location = (x, y, z)
    o.rotation_euler = (rx, ry, giro)
    _poe(o, m)
    return _bisel(o, b)


def tubo(pts, r, m, fecha=False):
    c = bpy.data.curves.new("t", "CURVE")
    c.dimensions = "3D"
    c.bevel_depth = r
    c.bevel_resolution = 6
    s = c.splines.new("BEZIER")
    s.bezier_points.add(len(pts) - 1)
    for p, q in zip(s.bezier_points, pts):
        p.co = q
        p.handle_left_type = p.handle_right_type = "AUTO"
    s.use_cyclic_u = fecha
    c.use_fill_caps = True
    o = bpy.data.objects.new("t", c)
    bpy.context.collection.objects.link(o)
    c.materials.append(m if not isinstance(m, str) else mat(m))
    return o


def texto(t, x, y, z, tam, m, esp=.08, rx=math.pi / 2, giro=0, b=.015):
    global FONTE
    c = bpy.data.curves.new("x", "FONT")
    if FONTE is None:
        FONTE = bpy.data.fonts.load("/work/fonte/overpass-900.ttf")
    c.font = FONTE
    c.body = t
    c.size = tam
    c.extrude = esp
    c.bevel_depth = b
    c.bevel_resolution = 3
    c.align_x = "CENTER"
    c.align_y = "CENTER"
    o = bpy.data.objects.new("x", c)
    bpy.context.collection.objects.link(o)
    o.location = (x, y, z)
    o.rotation_euler = (rx, 0, giro)
    c.materials.append(m if not isinstance(m, str) else mat(m))
    return o


def grupo(antes, x=0, y=0, z=0, giro=0, esc=1):
    """Junta o que foi criado depois de `antes` (set de objetos) sob um pai."""
    novos = [o for o in bpy.data.objects if o not in antes and o.parent is None]
    pai = bpy.data.objects.new("g", None)
    bpy.context.collection.objects.link(pai)
    for o in novos:
        o.parent = pai
    pai.location = (x, y, z)
    pai.rotation_euler = (0, 0, giro)
    pai.scale = (esc,) * 3
    return pai


def peca(f):
    """Decorador: a peca e desenhada na origem e posta no lugar com x, y, z, giro, esc."""
    def g(x=0, y=0, z=0, giro=0, esc=1, **k):
        antes = set(bpy.data.objects)
        f(**k)
        return grupo(antes, x, y, z, giro, esc)
    return g


# ------------------------------------------------------------------ terreno
def terreno(alt, cor, x0, x1, y0, y1, n=140):
    """Malha com altura alt(x, y). `cor(x, y, z)` devolve (cor1, cor2, mistura)."""
    me = bpy.data.meshes.new("chao")
    nx, ny = n, max(8, int(n * (y1 - y0) / (x1 - x0)))
    vs, fs = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny
            vs.append((x, y, alt(x, y)))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            fs.append((a, a + 1, a + nx + 2, a + nx + 1))
    me.from_pydata(vs, [], fs)
    tinta = me.color_attributes.new("tinta", "FLOAT_COLOR", "POINT")
    for i, v in enumerate(vs):
        c1, c2, k = cor(*v)
        c1, c2 = hexa(COR.get(c1, c1)), hexa(COR.get(c2, c2))
        k = max(0, min(1, k))
        tinta.data[i].color = [p * (1 - k) + q * k for p, q in zip(c1, c2)]
    o = bpy.data.objects.new("chao", me)
    bpy.context.collection.objects.link(o)
    m = bpy.data.materials.new("chao")
    m.use_nodes = True
    nt = m.node_tree
    p = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    t = nt.nodes.new("ShaderNodeVertexColor")
    t.layer_name = "tinta"
    nt.links.new(t.outputs[0], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = .9
    me.materials.append(m)
    for f in me.polygons:
        f.use_smooth = True
    return o


def rampa(a, b, t):
    t = max(0, min(1, (t - a) / (b - a)))
    return t * t * (3 - 2 * t)


def onda(x, y, f, s=0):
    return noise.noise(Vector((x * f, y * f, s)))


def bez(p, t):
    n = len(p) // 3
    i = min(int(t * n), n - 1)
    u = t * n - i
    a, b, c, d = p[3 * i:3 * i + 4]
    v = 1 - u
    return tuple(v ** 3 * a[k] + 3 * v * v * u * b[k] + 3 * v * u * u * c[k] + u ** 3 * d[k] for k in (0, 1))


def fita(curva, larg, m, alt, ds=(0, 1), sobe=.03, n=200, lado=0):
    """Faixa que segue uma curva (pontos bezier em x,y) apoiada em alt(x, y)."""
    vs, fs = [], []
    for i in range(n + 1):
        t = ds[0] + (ds[1] - ds[0]) * i / n
        x, y = bez(curva, t)
        x2, y2 = bez(curva, min(1, t + .002))
        x1, y1 = bez(curva, max(0, t - .002))
        dx, dy = x2 - x1, y2 - y1
        k = math.hypot(dx, dy) or 1
        nx, ny = -dy / k, dx / k
        z = alt(x, y) + sobe
        for s in (-1, 1):
            w = lado + s * larg / 2
            vs.append((x + nx * w, y + ny * w, z))
        if i:
            a = 2 * i
            fs.append((a - 2, a - 1, a + 1, a))
    me = bpy.data.meshes.new("fita")
    me.from_pydata(vs, [], fs)
    o = bpy.data.objects.new("fita", me)
    bpy.context.collection.objects.link(o)
    _poe(o, m)
    s = o.modifiers.new("s", "SOLIDIFY")
    s.thickness = .05
    s.offset = 0
    return o


# -------------------------------------------------------------------- pecas
@peca
def arvore(cor="mato", h=1.0):
    cil(0, 0, 0, .09, h * .7, "madeira2", .06)
    for x, y, z, r in ((0, 0, 1.0, .5), (.28, .1, .78, .34), (-.27, -.08, .8, .36), (.02, -.24, .74, .32)):
        bola(x, y, z * h, r, cor, sz=.92)


@peca
def pinheiro(cor="verde2"):
    cil(0, 0, 0, .08, .4, "madeira2")
    for i, (r, z) in enumerate(((.52, .3), (.42, .66), (.3, 1.0))):
        cil(0, 0, z, r, .55, cor, .06, b=.05)


@peca
def carnauba(h=2.4, cor="verde2"):
    cil(0, 0, 0, .1, h, "madeira", .07)
    rnd = random.Random(int(h * 100))
    for k in range(44):
        a, e = rnd.uniform(0, 6.283), rnd.uniform(-.5, 1.35)
        d = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
        p = Vector((0, 0, h)) + d * .46
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=.2, radius2=.02, depth=.46, location=p,
                                        rotation=(-d).to_track_quat("Z", "Y").to_euler())
        o = _poe(bpy.context.object, cor if k % 3 else "verde", False)
        o.scale = (1, .22, 1)


@peca
def arbusto(cor="verde3"):
    for x, y, r in ((0, 0, .26), (.24, .05, .19), (-.22, .04, .2)):
        bola(x, y, r * .7, r, cor, sub=3)


@peca
def carro(cor="vermelho", sirene=False, faixa=None):
    for x in (-.52, .52):
        for y in (-.36, .36):
            cil(x, y - .07, .06, .19, .14, "preto", rx=math.pi / 2, b=.03).location = (x, y, .19)
            cil(x, y, 0, .09, .16, "metal", rx=math.pi / 2, b=.01).location = (x, y, .19)
    caixa(0, 0, .16, 1.75, .8, .36, cor, b=.13)
    caixa(-.06, 0, .46, 1.0, .7, .36, "petroleo", b=.12)
    caixa(-.06, 0, .72, .84, .66, .12, cor, b=.05)
    if faixa:
        caixa(0, 0, .3, 1.70, .815, .1, faixa, b=.02)
    for y in (-.27, .27):
        caixa(.86, y, .32, .06, .16, .1, mat("creme", .3, 14, dia=.6), b=.03)
        caixa(-.86, y, .32, .05, .16, .1, mat("vermelho", .3, 5), b=.02)
    if sirene:
        caixa(-.06, 0, .83, .16, .5, .05, "metal", b=.02)
        caixa(-.06, -.14, .86, .15, .22, .1, mat("vermelho", .25, 16, dia=1.2), b=.04)
        caixa(-.06, .14, .86, .15, .22, .1, mat("azul", .25, 16, dia=1.2), b=.04)


@peca
def onibus(cor="amarelo"):
    for x in (-.85, .85):
        for y in (-.42, .42):
            cil(x, y, 0, .22, .16, "preto", rx=math.pi / 2).location = (x, y, .22)
    caixa(0, 0, .18, 2.7, .95, 1.1, cor, b=.14)
    for i in range(4):
        for y in (-.47, .47):
            caixa(-.95 + i * .56, y, .68, .46, .05, .38, mat("vidro", .15, 4), b=.04)
    caixa(1.34, 0, .62, .05, .78, .46, mat("vidro", .15, 4), b=.05)
    caixa(0, 0, .42, 2.72, .97, .08, "branco", b=.01)


@peca
def predio(cor="creme", dx=1.4, dy=1.2, andares=4, colunas=3, topo="petroleo2", semente=1, porta=True):
    rnd = random.Random(semente)
    h = andares * .55 + .35
    caixa(0, 0, 0, dx, dy, h, cor, b=.06)
    caixa(0, 0, h - .02, dx + .1, dy + .1, .12, topo, b=.04)
    for a in range(andares):
        z = .42 + a * .55
        for c in range(colunas):
            x = (c - (colunas - 1) / 2) * (dx - .25) / colunas
            if a == 0 and porta and c == colunas // 2:
                caixa(x, -dy / 2, .02, .3, .08, .5, "madeira", b=.03)
                continue
            aceso = rnd.random() < .6
            caixa(x, -dy / 2, z, (dx - .25) / colunas * .66, .07, .32,
                  mat("#ffd98a" if NOITE and aceso else "vidro", .2, 5 if aceso else 0), b=.03)
        for c in range(2):
            y = (c - .5) * (dy - .2) / 2
            aceso = rnd.random() < .5
            for s in (-1, 1):
                caixa(s * dx / 2, y, z, .07, (dy - .2) / 2 * .6, .32,
                      mat("#ffd98a" if NOITE and aceso else "vidro", .2, 5 if aceso else 0), b=.03)


@peca
def casa(cor="branco", telhado="coral"):
    caixa(0, 0, 0, 1.0, .9, .6, cor, b=.03)
    prisma([(-.6, 0), (.6, 0), (0, .46)], 1.06, telhado, 0, .53, .58, rx=math.pi / 2, b=.03)
    caixa(-.2, -.45, 0, .22, .06, .4, "madeira", b=.02)
    caixa(.22, -.45, .2, .26, .06, .22, mat("#ffd98a" if NOITE else "vidro", .2, 7), b=.02)


@peca
def igreja():
    caixa(0, .5, 0, 1.0, 1.6, .95, "branco", b=.03)
    prisma([(-.58, 0), (.58, 0), (0, .5)], 1.7, "coral", 0, 1.35, .93, rx=math.pi / 2)
    caixa(0, -.35, 0, .62, .55, 1.7, "branco", b=.03)
    caixa(0, -.35, 1.68, .7, .63, .08, "amarelo", b=.02)
    cil(0, -.35, 1.74, .42, .7, "azul", 0, v=4, b=.02, giro=math.pi / 4)
    caixa(0, -.35, 2.38, .05, .05, .34, "amarelo", b=.01)
    caixa(0, -.35, 2.52, .2, .05, .05, "amarelo", b=.01)
    caixa(0, -.63, 0, .28, .05, .5, "madeira", b=.04)
    cil(0, -.6, 1.2, .13, .06, mat("#ffd98a" if NOITE else "vidro", .2, 7), rx=math.pi / 2)


@peca
def semaforo3d(aceso="g", poste=2.3, braco=0):
    cil(0, 0, 0, .18, .12, "petroleo")
    cil(0, 0, .1, .07, poste, "petroleo2")
    x = 0
    if braco:
        caixa(-braco / 2, 0, poste - .02, braco, .1, .1, "petroleo2", b=.03)
        x = -braco
    _caixa_do_semaforo(x, poste - (.95 if braco else .1), aceso)


def _caixa_do_semaforo(x, z, aceso, esc=1):
    caixa(x, 0, z, .52 * esc, .38 * esc, 1.32 * esc, "petroleo", b=.12 * esc)
    for i, (k, c, apagado) in enumerate((("g", "#22d07a", "#174b36"), ("a", "#ffc21f", "#5a481a"), ("r", "#ff4436", "#5a2323"))):
        zz = z + (.27 + i * .39) * esc
        on = k == aceso
        o = bola(x, -.17 * esc, zz, .155 * esc, mat(c if on else apagado, .25, 4 if on else 0, dia=1.1 if on else 0), sy=.55)
        _aba(x, -.19 * esc, zz, .185 * esc)


def _aba(x, y, z, r):
    """Meia-cana em cima da lente."""
    vs, fs, n = [], [], 18
    for i in range(n + 1):
        a = math.radians(-8 + 196 * i / n)
        for yy in (0, -.2 * r / .185):
            vs.append((x + r * math.cos(a), y + yy, z + r * math.sin(a)))
        if i:
            k = 2 * i
            fs.append((k - 2, k - 1, k + 1, k))
    me = bpy.data.meshes.new("aba")
    me.from_pydata(vs, [], fs)
    o = bpy.data.objects.new("aba", me)
    bpy.context.collection.objects.link(o)
    _poe(o, "preto")
    s = o.modifiers.new("s", "SOLIDIFY")
    s.thickness = .02


def _losango(r, c=.16):
    """Quadrado de ponta para cima com cantos arredondados."""
    pts = []
    for k in range(4):
        a = math.pi / 2 * k
        cx, cy = math.cos(a) * (r - c * 1.41), math.sin(a) * (r - c * 1.41)
        for i in range(7):
            b = a - math.pi / 4 + math.pi / 2 * i / 6
            pts.append((cx + c * math.cos(b), cy + c * math.sin(b)))
    return pts


@peca
def placa(tipo="curva", h=1.5):
    """Placas genericas de transito: advertencia (losango), pare, velocidade, seta."""
    cil(0, .06, 0, .05, h + .3, "metal")
    z = h + .3
    f = dict(rx=math.pi / 2)
    if tipo in ("curva", "atencao", "pedestre"):
        prisma(_losango(.56), .06, "preto", 0, 0, z, b=.01, **f)
        prisma(_losango(.51, .14), .04, "amarelo", 0, -.05, z, b=.01, **f)
        if tipo == "curva":
            tubo([(-.1, -.1, z - .24), (-.1, -.1, z - .02), (.1, -.1, z + .1), (.1, -.1, z + .2)], .04, "preto")
            prisma([(-.12, 0), (.12, 0), (0, .16)], .04, "preto", .1, -.08, z + .16, b=0, **f)
        elif tipo == "atencao":
            caixa(0, -.1, z - .06, .09, .04, .3, "preto", b=.03)
            bola(0, -.1, z - .19, .055, "preto")
        else:
            bola(.02, -.1, z + .22, .055, "preto")
            for a, b in (((0, z + .13), (-.02, z - .04)), ((-.02, z - .04), (.12, z - .24)), ((-.02, z - .04), (-.13, z - .24)), ((0, z + .1), (.14, z - .0)), ((0, z + .1), (-.13, z - .02))):
                tubo([(a[0], -.1, a[1]), ((a[0] + b[0]) / 2, -.1, (a[1] + b[1]) / 2), (b[0], -.1, b[1])], .032, "preto")
    elif tipo == "pare":
        o8 = lambda r: [(r * math.cos(math.pi / 8 + k * math.pi / 4), r * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)]
        prisma(o8(.54), .06, "branco", 0, 0, z, b=.01, **f)
        prisma(o8(.48), .04, "vermelho", 0, -.05, z, b=.01, **f)
        texto("PARE", 0, -.11, z, .33, "branco", .015, b=.004)
    elif tipo.isdigit():
        cil(0, 0, 0, .5, .07, "vermelho", rx=math.pi / 2, b=.01).location = (0, 0, z)
        cil(0, 0, 0, .38, .04, "branco", rx=math.pi / 2, b=.01).location = (0, -.05, z)
        texto(tipo, 0, -.09, z - .02, .44, "preto", .015, b=.004)
    elif tipo == "seta":
        caixa(0, 0, z - .28, 1.5, .08, .56, "verde2", b=.08)
        tubo([(-.5, -.07, z), (0, -.07, z), (.3, -.07, z)], .045, "branco")
        prisma([(0, -.17), (0, .17), (.26, 0)], .05, "branco", .28, -.04, z, b=0, **f)


@peca
def cone3d():
    caixa(0, 0, 0, .46, .46, .06, "laranja", b=.03)
    cil(0, 0, .05, .17, .55, "laranja", .04)
    cil(0, 0, .2, .137, .12, "branco", .108, b=0)


@peca
def poste_luz(h=2.2):
    cil(0, 0, 0, .1, .12, "petroleo")
    cil(0, 0, .1, .045, h, "petroleo2")
    cil(0, 0, h + .05, .16, .07, "petroleo", .1)
    bola(0, 0, h + .22, .15, mat("#ffe3a1", .3, 22, dia=.7))


@peca
def bandeira(cor="vermelho", h=1.6, tam=.8):
    cil(0, 0, 0, .035, h, "metal")
    vs, fs = [], []
    n = 16
    for i in range(n + 1):
        x = tam * i / n
        y = .07 * math.sin(i / n * 7) * (i / n)
        vs += [(x, y, h - .03), (x, y, h - .03 - tam * .6)]
        if i:
            k = 2 * i
            fs.append((k - 2, k - 1, k + 1, k))
    me = bpy.data.meshes.new("b")
    me.from_pydata(vs, [], fs)
    o = bpy.data.objects.new("b", me)
    bpy.context.collection.objects.link(o)
    _poe(o, cor)
    o.modifiers.new("s", "SOLIDIFY").thickness = .025


@peca
def livro(cor="azul", l=1.0, p=1.35, e=.24, faixa="amarelo"):
    """Livro deitado: capa, miolo e lombada."""
    caixa(0, 0, 0, l, p, .045, cor, b=.02)
    caixa(.02, 0, .04, l - .08, p - .08, e - .08, "creme", b=.01)
    caixa(0, 0, e - .045, l, p, .045, cor, b=.02)
    caixa(-l / 2 + .02, 0, 0, .06, p, e, cor, b=.028)
    caixa(-l / 2 - .012, p * .28, .02, .02, .1, e - .04, faixa, b=.005)
    caixa(-l / 2 - .012, -p * .28, .02, .02, .1, e - .04, faixa, b=.005)


@peca
def lapis(cor="amarelo", h=1.9, r=.13):
    cil(0, 0, 0, r, .2, "rosa", v=6, b=.02)
    cil(0, 0, .18, r * 1.03, .14, "metal", v=24, b=.01)
    cil(0, 0, .3, r, h, cor, v=6, b=.015)
    cil(0, 0, .3 + h, r, .34, "areia", r * .3, v=24, b=0)
    cil(0, 0, .3 + h + .33, r * .31, .1, "preto", .005, v=24, b=0)


@peca
def nuvem(cor="branco"):
    for x, y, z, r in ((0, 0, 0, .5), (.55, .05, -.1, .36), (-.55, .05, -.1, .38), (.22, -.1, .22, .34), (-.95, .1, -.2, .24), (.93, .1, -.2, .22)):
        bola(x, y, z, r, mat(cor, .9), sz=.85).visible_shadow = False


@peca
def coluna(h=2.0, r=.17, cor="pedra"):
    caixa(0, 0, 0, r * 3, r * 3, .1, cor, b=.03)
    cil(0, 0, .1, r, h - .2, cor, r * .86)
    for k in range(10):
        a = math.pi * 2 * k / 10
        cil(math.cos(a) * r * .93, math.sin(a) * r * .93, .16, .03, h - .34, "pedra2", .026, v=12, b=0)
    cil(0, 0, h - .14, r * .9, .08, cor, r * 1.4)
    caixa(0, 0, h - .08, r * 3, r * 3, .1, cor, b=.03)


@peca
def balanca(esc2=1):
    cil(0, 0, 0, .42, .1, "dourado")
    cil(0, 0, .1, .3, .08, "dourado", .1)
    cil(0, 0, .15, .05, 1.5, "dourado")
    bola(0, 0, 1.7, .1, "dourado")
    tubo([(-.85, 0, 1.45), (0, 0, 1.62), (.85, 0, 1.45)], .045, "dourado")
    for s in (-1, 1):
        for d in (-.26, .26):
            tubo([(s * .85, 0, 1.45), (s * .85 + d / 2, 0, 1.12), (s * .85 + d, 0, .8)], .012, "dourado")
        o = bola(s * .85, 0, .82, .34, "dourado", sz=.35)


@peca
def malhete():
    cil(0, 0, 0, .5, .12, "madeira2")
    cil(0, 0, .11, .4, .08, "madeira")
    a = math.radians(24)
    cil(0, 0, 0, .2, .78, "madeira", rx=math.pi / 2, b=.05).location = (0, 0, .52)
    for y in (-.27, .27):
        cil(0, 0, 0, .215, .08, "dourado", rx=math.pi / 2, b=.02).location = (0, y, .52)
    cil(0, 0, 0, .06, 1.6, "madeira2", ry=math.pi / 2 - a, b=.02).location = (.85, 0, .86)


@peca
def escudo(cor="azul_guarda", borda="amarelo", simbolo="estrela"):
    def forma(k):
        pts = [(-.8, .72), (-.4, .8), (0, .98), (.4, .8), (.8, .72)]
        for i in range(1, 16):
            t = i / 16
            pts.append((.8 * math.cos(t * math.pi / 2) ** .75, .72 - 1.75 * math.sin(t * math.pi / 2) ** 1.25))
        pts.append((0, -1.05))
        for i in range(15, 0, -1):
            t = i / 16
            pts.append((-.8 * math.cos(t * math.pi / 2) ** .75, .72 - 1.75 * math.sin(t * math.pi / 2) ** 1.25))
        return [(x * k, y * k) for x, y in pts]
    f = dict(rx=math.pi / 2, z=1.1)
    prisma(forma(1), .22, borda, 0, .11, b=.05, **f)
    prisma(forma(.84), .16, cor, 0, 0 - .06, b=.05, **f)
    if simbolo == "estrela":
        pts = [((.42 if i % 2 == 0 else .18) * math.sin(i * math.pi / 5), (.42 if i % 2 == 0 else .18) * math.cos(i * math.pi / 5)) for i in range(10)]
        prisma(pts, .1, borda, 0, -.2, rx=math.pi / 2, z=1.12, b=.025)
    else:
        tubo([(-.34, -.27, 1.12), (-.1, -.27, .86), (.4, -.27, 1.42)], .09, borda)


@peca
def dado(cor="coral"):
    caixa(0, 0, 0, .8, .8, .8, cor, b=.12)
    p = mat("branco", .4)
    for x, z in ((-.2, .2), (.2, .6), (0, .4)):
        bola(x, -.4, z, .075, p, sy=.35, sub=3)
    for x, y in ((-.2, -.2), (.2, .2), (-.2, .2), (.2, -.2)):
        bola(x, y, .8, .075, p, sz=.35, sub=3)
    for y, z in ((0, .4),):
        bola(.4, y, z, .09, p, sx=.35, sub=3)
        bola(-.4, y, z, .09, p, sx=.35, sub=3)


@peca
def notebook(tela="azul"):
    caixa(0, 0, 0, 2.3, 1.5, .1, "metal", b=.05)
    for i in range(4):
        for k in range(11):
            caixa(-.94 + k * .188, .38 - i * .19, .09, .15, .14, .04, "petroleo", b=.02)
    caixa(0, -.5, .09, .7, .34, .02, "calcada", b=.02)
    antes = set(bpy.data.objects)
    caixa(0, 0, 0, 2.3, .09, 1.5, "metal", b=.05)
    caixa(0, -.04, .08, 2.12, .03, 1.34, mat(tela, .3, 2.2, dia=.55), b=.03)
    for i, (l, c) in enumerate(((1.1, "branco"), (.75, "amarelo"), (1.3, "branco"), (.55, "#7fe3b5"))):
        caixa(-.85 + l / 2, -.07, 1.12 - i * .22, l, .02, .09, mat(c, .4, 3, dia=.8), b=.01)
    p = grupo(antes, 0, .74, .08)
    p.rotation_euler = (math.radians(-14), 0, 0)


@peca
def servidor(h=2.4):
    caixa(0, 0, 0, .95, .8, h, "petroleo", b=.06)
    n = int((h - .3) / .3)
    for i in range(n):
        caixa(0, -.39, .15 + i * .3, .8, .06, .22, "petroleo2", b=.03)
        for k, c in enumerate(("#3be08f", "#3be08f", "#ffc21f")):
            bola(-.3 + k * .12, -.43, .26 + i * .3, .032, mat(c, .3, 14, dia=3), sub=2)
        caixa(.18, -.42, .23 + i * .3, .34, .02, .05, "azul_claro", b=.005)


@peca
def cadeado(cor="amarelo"):
    tubo([(-.26, 0, .6), (-.26, 0, .85), (0, 0, 1.12), (.26, 0, .85), (.26, 0, .6)], .075, "metal")
    caixa(0, 0, 0, .86, .4, .72, cor, b=.12)
    cil(0, 0, 0, .1, .06, "petroleo", rx=math.pi / 2).location = (0, -.2, .42)
    caixa(0, -.2, .18, .08, .05, .22, "petroleo", b=.02)


# ------------------------------------------------------------ luz e camera
def limpa():
    global FONTE
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _mats.clear()
    FONTE = None


def ceu(baixo, alto, forca=1.0):
    """Fundo em degrade pela altura da imagem; a luz do ambiente usa a mesma cor."""
    w = bpy.data.worlds.new("c")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    cord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = hexa(baixo)
    ramp.color_ramp.elements[0].position = .42
    ramp.color_ramp.elements[1].color = hexa(alto)
    ramp.color_ramp.elements[1].position = 1
    fundo = nt.nodes.new("ShaderNodeBackground")
    amb = nt.nodes.new("ShaderNodeBackground")
    misto = nt.nodes.new("ShaderNodeMixShader")
    raio = nt.nodes.new("ShaderNodeLightPath")
    saida = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(cord.outputs["Window"], sep.inputs[0])
    nt.links.new(sep.outputs["Y"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], fundo.inputs[0])
    amb.inputs[0].default_value = hexa("#33507a" if NOITE else "#dfefff")
    amb.inputs[1].default_value = (.55 if NOITE else 1.0) * forca
    nt.links.new(raio.outputs["Is Camera Ray"], misto.inputs[0])
    nt.links.new(amb.outputs[0], misto.inputs[1])
    nt.links.new(fundo.outputs[0], misto.inputs[2])
    nt.links.new(misto.outputs[0], saida.inputs[0])


def sol(ang=(52, 0, -38), forca=3.4, cor=None):
    d = bpy.data.lights.new("s", "SUN")
    d.energy = forca * (.3 if NOITE else 1)
    d.angle = math.radians(5)
    d.color = hexa(cor or ("#9fc4ff" if NOITE else "#ffe9c4"))[:3]
    o = bpy.data.objects.new("s", d)
    o.rotation_euler = [math.radians(a) for a in ang]
    bpy.context.collection.objects.link(o)


def luz(x, y, z, forca, cor="#ffd28a", tam=.4):
    d = bpy.data.lights.new("p", "POINT")
    d.energy = forca
    d.shadow_soft_size = tam
    d.color = hexa(cor)[:3]
    o = bpy.data.objects.new("p", d)
    o.location = (x, y, z)
    bpy.context.collection.objects.link(o)


def camera(de, para, lente=42, sx=0, sy=0):
    c = bpy.data.cameras.new("c")
    c.lens = lente
    c.sensor_fit = "HORIZONTAL"
    c.shift_x, c.shift_y = sx, sy
    c.clip_end = 400
    o = bpy.data.objects.new("c", c)
    bpy.context.collection.objects.link(o)
    o.location = de
    o.rotation_euler = (Vector(para) - Vector(de)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = o
    return o


def astro(x, y, z, r):
    """Sol de dia, lua a noite: disco sem sombra no fundo da cena."""
    o = bola(x, y, z, r, mat("#fff3c4" if not NOITE else "#f6f1da", 1, 1.15, dia=1.0))
    o.visible_shadow = False
    o.visible_diffuse = False
    return o


def imagem(caminho, w, h, amostras=96, transp=False):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples = amostras
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 5
    s.render.film_transparent = transp
    s.render.resolution_x, s.render.resolution_y = w, h
    s.render.resolution_percentage = 100
    s.view_settings.view_transform = "Khronos PBR Neutral"
    s.view_settings.look = "None"
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGBA" if transp else "RGB"
    s.render.filepath = caminho
    s.view_layers[0].material_override = None
    bpy.ops.render.render(write_still=True)


def profundidade(caminho, w, h, perto, longe):
    """Mapa de distancia (branco = perto) para o movimento em paralaxe."""
    m = bpy.data.materials.new("prof")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    cam = nt.nodes.new("ShaderNodeCameraData")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = perto
    mr.inputs["From Max"].default_value = longe
    mr.inputs["To Min"].default_value = 1
    mr.inputs["To Max"].default_value = .08
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(cam.outputs["View Distance"], mr.inputs["Value"])
    nt.links.new(mr.outputs[0], em.inputs[0])
    nt.links.new(em.outputs[0], out.inputs[0])
    s = bpy.context.scene
    mundo = s.world
    s.world = bpy.data.worlds.new("preto")
    s.world.use_nodes = True
    for n in s.world.node_tree.nodes:
        if n.type == "BACKGROUND":
            n.inputs[1].default_value = 0
    s.view_layers[0].material_override = m
    s.cycles.samples = 4
    s.cycles.use_denoising = False
    s.view_settings.view_transform = "Raw"
    s.render.film_transparent = False
    s.render.resolution_x, s.render.resolution_y = w, h
    s.render.image_settings.color_mode = "BW"
    s.render.filepath = caminho
    bpy.ops.render.render(write_still=True)
    s.view_layers[0].material_override = None
    s.world = mundo
