# -*- coding: utf-8 -*-
"""Taxonomia de classificacao das questoes Consulpam.

Cada topico e uma lista de padroes. A pontuacao de um topico numa questao e o
numero de padroes DISTINTOS que casam — assim uma questao que so menciona
"transito" de passagem nao rouba a classificacao de uma que fala de "infracao
gravissima" e "multa".

Os topicos batem com os assuntos do edital 003/2026 de Jaguaribe. O grupo
"FORA" mede quanto das provas de OUTROS cargos cai em materia que Jaguaribe
nao cobra — isso permite descontar o ruido do ranking.
"""

TAXONOMIA = {
    # ---------------- LEGISLACAO DE TRANSITO ----------------
    "CTB - Infracoes e penalidades": [
        r"infra[çc][ãa]o de tr[âa]nsito", r"grav[íi]ssima",
        r"infra[çc][õo]es? .{0,30}(leve|m[ée]dia|grave)", r"multa",
        r"natureza da infra[çc][ãa]o", r"penalidade",
        r"suspens[ãa]o do direito de dirigir", r"cassa[çc][ãa]o",
        r"pontua[çc][ãa]o .{0,20}carteira",
    ],
    "CTB - Habilitacao e CNH": [
        r"\bCNH\b", r"habilita[çc][ãa]o", r"categoria [A-E]\b",
        r"permiss[ãa]o para dirigir", r"carteira nacional",
        r"exame (te[óo]rico|pr[áa]tico|toxicol[óo]gico)",
    ],
    "CTB - Sinalizacao": [
        r"sinaliza[çc][ãa]o", r"sem[áa]foro|sinal luminoso",
        r"placas? de (regulamenta[çc][ãa]o|advert[êe]ncia|indica[çc][ãa]o)",
        r"sinais? (vertical|horizontal|sonoro|de apito)",
        r"marca[çc][õa]?[eo]?s? vi[áa]ria|faixa cont[íi]nua",
        r"ordem de preval[êe]ncia", r"gestos? (do agente|de)",
    ],
    "CTB - Normas de circulacao e conduta": [
        r"circula[çc][ãa]o", r"prefer[êe]ncia de passagem", r"ultrapassagem",
        r"velocidade (m[áa]xima|permitida)", r"faixa da direita|acostamento",
        r"convers[ãa]o [àa] (esquerda|direita)", r"cruzamento",
        r"parar e estacionar|estacionamento",
    ],
    "CTB - Crimes de transito": [
        r"crime de tr[âa]nsito", r"homic[íi]dio culposo na dire[çc][ãa]o",
        r"les[ãa]o corporal culposa na dire[çc][ãa]o",
        r"embriaguez ao volante", r"racha|competi[çc][ãa]o n[ãa]o autorizada",
        r"omiss[ãa]o de socorro",
    ],
    # Citar "Resolucao CONTRAN n. X" NAO quer dizer Sistema Nacional de
    # Transito: a banca usa a resolucao como FONTE de qualquer assunto (PBTC,
    # medidor de velocidade, vaga de idoso). Misturar os dois inflava o SNT.
    "CTB - Resolucoes do CONTRAN (citadas por numero)": [
        r"Resolu[çc][ãa]o (do )?CONTRAN",
        r"Resolu[çc][ãa]o n\.? ?[ºo°]? ?\d{2,3}",
        r"conforme (a )?resolu[çc][ãa]o",
        r"previstas? nesta Resolu[çc][ãa]o",
    ],
    "CTB - Sistema Nacional de Transito": [
        r"Sistema Nacional de Tr[âa]nsito|\bSNT\b",
        r"DENATRAN|SENATRAN", r"DETRAN",
        r"[óo]rg[ãa]os? (executivos?|normativos?) de tr[âa]nsito", r"JARI",
        r"compet[êe]ncia .{0,25}munic[íi]pio.{0,25}tr[âa]nsito",
    ],
    "CTB - Veiculos, registro e licenciamento": [
        r"licenciamento de ve[íi]culo|licenciamento anual", r"registro de ve[íi]culo",
        r"\bCRLV\b|\bCRV\b", r"equipamentos? obrigat[óo]rios?",
        r"classifica[çc][ãa]o dos ve[íi]culos",
        r"transporte escolar|condu[çc][ãa]o de escolares",
        r"placa de identifica[çc][ãa]o",
    ],
    "CTB - Medidas administrativas e autuacao": [
        r"medida administrativa", r"auto de infra[çc][ãa]o", r"autua[çc][ãa]o",
        r"notifica[çc][ãa]o .{0,20}autua", r"reten[çc][ãa]o do ve[íi]culo",
        r"remo[çc][ãa]o do ve[íi]culo", r"recolhimento do documento",
        r"defesa pr[ée]via|recurso .{0,20}JARI",
    ],
    "CTB - Pedestres e nao motorizados": [
        r"pedestre", r"ciclista|bicicleta|cicloви|cicloviári",
        r"faixa de pedestre", r"passeio p[úu]blico|cal[çc]ada",
        r"ve[íi]culos? n[ãa]o motorizados?", r"tra[çc][ãa]o animal",
    ],
    "CTB - Educacao para o transito e cidadao": [
        r"educa[çc][ãa]o para o tr[âa]nsito", r"campanha educativa",
    ],
    "CTB - Engenharia de trafego e fiscalizacao": [
        r"engenharia de tr[áa]fego", r"policiamento ostensivo de tr[âa]nsito",
        r"fiscaliza[çc][ãa]o de tr[âa]nsito", r"opera[çc][ãa]o de tr[âa]nsito",
        r"agente da autoridade de tr[âa]nsito",
    ],
    # ---------------- LINGUA PORTUGUESA ----------------
    "PORT - Interpretacao e compreensao de texto": [
        r"de acordo com o texto", r"segundo o texto",
        r"o texto (afirma|defende|sugere|trata)", r"a ideia (principal|central)",
        r"depreende-se", r"infer[êe]ncia|infere-se", r"no texto, o autor",
        r"tema (central|do texto)", r"com base no texto",
    ],
    "PORT - Ortografia, acentuacao e crase": [
        r"acentua[çc][ãa]o|acento (gr[áa]fico|agudo|circunflexo)",
        r"\bcrase\b|sinal indicativo de crase",
        r"ortografia|grafad[ao]s? (corretamente|incorretamente)",
        r"escrit[ao]s? corretamente", r"prox[íi]tona|parox[íi]tona|oxítona",
    ],
    "PORT - Classes de palavras e morfologia": [
        r"classe (gramatical|de palavras)",
        r"substantivo|adjetivo|adv[ée]rbio|preposi[çc][ãa]o|conjun[çc][ãa]o",
        r"pronome (pessoal|possessivo|demonstrativo|relativo|obl[íi]quo)",
        r"numeral|interjei[çc][ãa]o", r"morfologi",
        r"flex[ãa]o (nominal|verbal|de g[êe]nero)", r"artigo (definido|indefinido)",
    ],
    "PORT - Sintaxe: termos da oracao e periodo": [
        r"sujeito (simples|composto|oculto|indeterminado)",
        r"predicado (verbal|nominal)", r"objeto (direto|indireto)",
        r"adjunto (adnominal|adverbial)", r"aposto|vocativo",
        r"ora[çc][õãa][eo]?s? (subordinada|coordenada|principal)",
        r"per[íi]odo (simples|composto)", r"coordena[çc][ãa]o e subordina[çc][ãa]o",
        r"complemento nominal", r"agente da passiva", r"voz (passiva|ativa)",
    ],
    "PORT - Concordancia": [
        r"concord[âa]ncia (nominal|verbal)", r"concordam? (com o sujeito|em g[êe]nero)",
    ],
    "PORT - Regencia e transitividade": [
        r"reg[êe]ncia (nominal|verbal)", r"transitiv(o|a|idade)",
        r"verbo (transitivo|intransitivo)",
    ],
    "PORT - Pontuacao": [
        r"pontua[çc][ãa]o", r"\bv[íi]rgula\b", r"ponto e v[íi]rgula",
        r"dois-pontos", r"retic[êe]ncias",
    ],
    "PORT - Colocacao pronominal": [
        r"coloca[çc][ãa]o pronominal", r"pr[óo]clise|[êe]nclise|mes[óo]clise",
    ],
    "PORT - Semantica e sentido dos vocabulos": [
        r"sin[ôo]nimo|ant[ôo]nimo",
        r"sentido (denotativo|conotativo|figurado|pr[óo]prio)",
        r"campo sem[âa]ntico|sem[âa]ntica",
        r"significado da palavra|sentido do voc[áa]bulo",
        r"poliss[êe]m|hom[ôo]nimo|par[ôo]nimo", r"substitu[íi]d[ao] por",
    ],
    "PORT - Figuras de linguagem": [
        r"figura de linguagem",
        r"met[áa]fora|meton[íi]mia|hip[ée]rbole|eufemismo|iron[ia]|"
        r"personifica[çc][ãa]o|prosopopeia|ant[íi]tese|pleonasmo",
    ],
    "PORT - Coesao e coerencia": [
        r"coes[ãa]o|coer[êe]ncia|coeso", r"elemento coesivo|conectivo",
        r"refer[êe]ncia (anaf[óo]rica|cataf[óo]rica)", r"progress[ãa]o tem[áa]tica",
    ],
    "PORT - Tipos e generos textuais": [
        r"g[êe]nero textual", r"tipo (textual|de texto)",
        r"texto (narrativo|descritivo|dissertativo|argumentativo|injuntivo|expositivo)",
        r"editorial|cr[ôo]nica|not[íi]cia|reportagem|charge",
    ],
    "PORT - Fonologia": [
        r"fonema|fonologia", r"encontro (voc[áa]lico|consonantal)", r"d[íi]grafo",
        r"divis[ãa]o sil[áa]bica|s[íi]laba t[ôo]nica", r"ditongo|hiato|tritongo",
    ],
    "PORT - Variedade linguistica": [
        r"variedade lingu[íi]stica|varia[çc][ãa]o lingu[íi]stica",
        r"norma (culta|padr[ãa]o)", r"registro (formal|informal)",
        r"linguagem (formal|informal|coloquial)",
    ],
    "PORT - Verbos: tempos e modos": [
        r"tempo verbal|modo (indicativo|subjuntivo|imperativo)", r"conjuga[çc][ãa]o",
        r"pret[ée]rito (perfeito|imperfeito|mais-que-perfeito)",
        r"futuro do (presente|pret[ée]rito)", r"ger[úu]ndio|partic[íi]pio|infinitivo",
    ],
    # ---------------- INFORMATICA ----------------
    "INFO - Aplicativos de escritorio": [
        r"\bWord\b|\bExcel\b|\bPowerPoint\b", r"planilha", r"editor de textos?",
        r"Google (Docs|Sheets|Slides|Workspace)", r"c[ée]lula [A-H]\d",
        r"f[óo]rmula .{0,15}(SOMA|M[ÉE]DIA|SE)", r"LibreOffice|BrOffice",
    ],
    "INFO - Seguranca da informacao": [
        r"malware|v[íi]rus de computador|worm|trojan|cavalo de tr[óo]ia|ransomware|spyware",
        r"antiv[íi]rus|firewall", r"phishing", r"seguran[çc]a da informa[çc][ãa]o",
        r"\bbackup\b", r"criptografi",
    ],
    "INFO - Internet, redes e navegadores": [
        r"navegador|browser|Chrome|Firefox|Microsoft Edge",
        r"\bURL\b|\bHTTP|\bDNS\b|endere[çc]o IP", r"Internet e Intranet|intranet",
        r"rede de computadores|\bLAN\b|\bWAN\b", r"\bWi-?Fi\b",
        r"correio eletr[ôo]nico|e-?mail",
    ],
    "INFO - Sistema operacional e arquivos": [
        r"sistema operacional", r"Windows ?(1[01]|Explorer)", r"Linux|Ubuntu",
        r"pasta|diret[óo]rio", r"[áa]rea de trabalho|barra de tarefas",
        r"atalho .{0,10}(teclado|Ctrl)", r"Ctrl ?\+ ?[A-Z]",
    ],
    "INFO - Nuvem e hardware": [
        r"computa[çc][ãa]o em nuvem|cloud", r"\bIaaS\b|\bPaaS\b|\bSaaS\b",
        r"hardware|perif[ée]rico",
        r"mem[óo]ria (RAM|ROM)|processador|\bHD\b|\bSSD\b",
        r"arquitetura de computadores",
    ],
    # ---------------- MATEMATICA E RL ----------------
    "MAT - Raciocinio logico": [
        r"racioc[íi]nio l[óo]gico", r"proposi[çc][ãa]o",
        r"nega[çc][ãa]o da proposi[çc][ãa]o", r"tabela[- ]verdade",
        r"silogismo|conclus[ãa]o v[áa]lida",
        r"sequ[êe]ncia .{0,20}(num[ée]rica|l[óo]gica)",
    ],
    "MAT - Porcentagem, regra de tres e problemas": [
        r"porcentagem|por cento|\d+%", r"regra de tr[êe]s",
        r"desconto|acr[ée]scimo|aumento de", r"juros? (simples|composto)",
        r"propor[çc][ãa]o|raz[ãa]o entre",
    ],
    "MAT - Conjuntos e operacoes": [
        r"conjunto (num[ée]rico|[AB])",
        r"n[úu]meros? (naturais|inteiros|racionais|primos)", r"\bMMC\b|\bMDC\b",
        r"fra[çc][ãa]o|divis[íi]vel por", r"equa[çc][ãa]o do (primeiro|segundo) grau",
    ],
    "MAT - Geometria e medidas": [
        r"geometria|[áa]rea do (quadrado|ret[âa]ngulo|tri[âa]ngulo|c[íi]rculo)",
        r"per[íi]metro|volume do", r"metro quadrado|\bm[²2]\b|cent[íi]metro",
        r"sistema de medidas", r"[âa]ngulo",
    ],
    "MAT - Estatistica": [
        r"estat[íi]stica", r"m[ée]dia (aritm[ée]tica|ponderada)", r"mediana|moda",
        r"gr[áa]fico de (barras|setores|linhas)",
        r"tabela .{0,15}(dados|frequ[êe]ncia)",
    ],
    # ---------------- DIREITO ADMINISTRATIVO ----------------
    "D.ADM - Principios da Administracao": [
        r"princ[íi]pios? da administra[çc][ãa]o", r"\bLIMPE\b",
        r"(legalidade|impessoalidade|moralidade|publicidade|efici[êe]ncia)"
        r".{0,40}(princ[íi]pio|administra)",
        r"princ[íi]pio da (supremacia|indisponibilidade)",
    ],
    "D.ADM - Poderes administrativos": [
        r"poder de pol[íi]cia",
        r"poder (hier[áa]rquico|disciplinar|regulamentar|normativo|vinculado|discricion[áa]rio)",
        r"poderes administrativos",
    ],
    "D.ADM - Atos administrativos": [
        r"ato administrativo", r"atributos? do ato",
        r"presun[çc][ãa]o de legitimidade|imperatividade|autoexecutoriedade",
        r"requisitos? do ato|compet[êe]ncia, finalidade, forma",
        r"anula[çc][ãa]o|revoga[çc][ãa]o|convalida[çc][ãa]o",
    ],
    "D.ADM - Licitacoes e contratos": [
        r"licita[çc][ãa]o", r"14\.133|8\.666",
        r"preg[ãa]o|concorr[êe]ncia|tomada de pre[çc]os|leil[ãa]o|di[áa]logo competitivo",
        r"contrato administrativo", r"dispensa|inexigibilidade",
    ],
    "D.ADM - Servidores, cargo e funcao": [
        r"servidor p[úu]blico", r"cargo (p[úu]blico|efetivo|em comiss[ãa]o)",
        r"emprego p[úu]blico|fun[çc][ãa]o p[úu]blica",
        r"est[áa]gio probat[óo]rio|estabilidade", r"regime jur[íi]dico",
    ],
    "D.ADM - Improbidade administrativa": [
        r"improbidade", r"8\.429", r"enriquecimento il[íi]cito|preju[íi]zo ao er[áa]rio",
        r"atenta contra os princ[íi]pios da administra",
    ],
    "D.ADM - Servicos e orgaos publicos": [
        r"servi[çc]o p[úu]blico", r"[óo]rg[ãa]o p[úu]blico",
        r"concess[ãa]o|permiss[ãa]o .{0,20}servi[çc]o",
        r"administra[çc][ãa]o (direta|indireta)",
        r"autarquia|funda[çc][ãa]o p[úu]blica|sociedade de economia mista|empresa p[úu]blica",
        r"Estado, Governo e Administra",
    ],
    "D.ADM - Processo administrativo": [
        r"processo administrativo", r"9\.784",
        r"sindic[âa]ncia|processo disciplinar|\bPAD\b",
    ],
    # ---------------- DIREITO CONSTITUCIONAL ----------------
    "D.CONST - Direitos e garantias fundamentais (art. 5o)": [
        r"direitos e (garantias|deveres) (fundamentais|individuais)",
        r"art(igo)?\.? ?5[ºo°]",
        r"habeas (corpus|data)|mandado de (seguran[çc]a|injun[çc][ãa]o)|a[çc][ãa]o popular",
        r"inviolabilidade (do domic[íi]lio|da intimidade|de correspond)",
        r"ningu[ée]m ser[áa] (obrigado|submetido|preso)",
    ],
    "D.CONST - Seguranca publica (art. 144)": [
        r"art(igo)?\.? ?144",
        r"seguran[çc]a p[úu]blica .{0,40}(dever do estado|[óo]rg[ãa]os)",
        r"pol[íi]cia (federal|rodovi[áa]ria|civil|militar) .{0,30}(compete|[óo]rg[ãa]o)",
        r"guardas? municipa(l|is)", r"corpo de bombeiros militar",
    ],
    "D.CONST - Organizacao do Estado e Municipios": [
        r"organiza[çc][ãa]o (pol[íi]tico-administrativa|do estado)",
        r"munic[íi]pios? .{0,40}(reger-se-[áa]|lei org[âa]nica|compet[êe]ncia)",
        r"uni[ãa]o, os estados|Distrito Federal e os Munic[íi]pios",
        r"compet[êe]ncia (privativa|concorrente|comum)",
    ],
    "D.CONST - Administracao Publica na CF (arts. 37-41)": [
        r"art(igo)?\.? ?3[789]|art(igo)?\.? ?4[01]",
        r"administra[çc][ãa]o p[úu]blica direta e indireta .{0,40}obedecer[áa]",
        r"concurso p[úu]blico de provas", r"acumula[çc][ãa]o remunerada de cargos",
        r"teto remunerat[óo]rio",
    ],
    "D.CONST - Principios fundamentais (arts. 1o-4o)": [
        r"princ[íi]pios fundamentais", r"fundamentos da Rep[úu]blica",
        r"soberania, a cidadania|dignidade da pessoa humana .{0,20}fundamento",
        r"objetivos fundamentais", r"separa[çc][ãa]o dos poderes",
    ],
    "D.CONST - Direitos sociais (arts. 6o-11)": [
        r"direitos sociais", r"sal[áa]rio m[íi]nimo .{0,30}(direito|constitui)",
        r"\bFGTS\b|d[ée]cimo terceiro|f[ée]rias anuais remuneradas",
    ],
    "D.CONST - Nacionalidade e direitos politicos": [
        r"nacionalidade", r"brasileiro (nato|naturalizado)", r"direitos pol[íi]ticos",
        r"alistamento eleitoral|voto .{0,20}(obrigat[óo]rio|facultativo)",
        r"elegibilidade|inelegibilidade",
    ],
    # ---------------- DIREITO PENAL ----------------
    "PENAL - Crimes contra a Administracao Publica": [
        r"crimes? contra a administra[çc][ãa]o p[úu]blica",
        r"peculato|concuss[ãa]o|corrup[çc][ãa]o (passiva|ativa)|prevarica[çc][ãa]o",
        r"funcion[áa]rio p[úu]blico .{0,30}(crime|para efeitos penais)",
        r"desacato|resist[êe]ncia|desobedi[êe]ncia",
    ],
    "PENAL - Crimes contra a pessoa": [
        r"crimes? contra a pessoa", r"homic[íi]dio (simples|qualificado|culposo)",
        r"les[ãa]o corporal", r"amea[çc]a|c[áa]rcere privado|constrangimento ilegal",
        r"feminic[íi]dio",
    ],
    "PENAL - Crimes contra o patrimonio": [
        r"crimes? contra o patrim[ôo]nio",
        r"furto|roubo|extors[ãa]o|estelionato|recepta[çc][ãa]o|apropria[çc][ãa]o ind[ée]bita",
    ],
    "PENAL - Parte geral": [
        r"(dolo|culpa) .{0,25}(crime|agente)", r"tentativa|crime consumado",
        r"excludentes? de (ilicitude|culpabilidade)",
        r"leg[íi]tima defesa|estado de necessidade", r"concurso de (pessoas|crimes)",
        r"imputabilidade",
    ],
    # ---------------- FORA DO EDITAL DE JAGUARIBE ----------------
    "FORA - Estatuto da Guarda Municipal (Lei 13.022)": [
        r"13\.022", r"estatuto geral das guardas",
        r"guarda municipal .{0,40}(compet[êe]ncia|atribui)",
    ],
    "FORA - ECA, Idoso, Maria da Penha e leis especiais": [
        r"\bECA\b|estatuto da crian[çc]a", r"8\.069", r"estatuto do idoso|10\.741",
        r"Maria da Penha|11\.340", r"lei de drogas|11\.343",
        r"estatuto do desarmamento|10\.826", r"abuso de autoridade|13\.869",
    ],
    "FORA - Atualidades, historia e geografia": [
        r"atualidades", r"hist[óo]ria (do|de) (Brasil|Cear[áa])", r"geografia",
        r"munic[íi]pio de .{0,25} foi (fundado|emancipado)",
        r"padroeir|anivers[áa]rio do munic[íi]pio",
    ],
    "FORA - Direitos humanos e etica no servico publico": [
        r"direitos humanos", r"declara[çc][ãa]o universal",
        r"[ée]tica no servi[çc]o p[úu]blico", r"c[óo]digo de [ée]tica",
    ],
    "FORA - Saude, meio ambiente e outros especificos": [
        r"endemias|dengue|Aedes", r"vigil[âa]ncia sanit[áa]ria",
        r"licenciamento ambiental|meio ambiente .{0,25}(crime|lei)", r"\bSUS\b",
        r"res[íi]duos s[óo]lidos",
    ],
}
