# -*- coding: utf-8 -*-
"""Padroes adicionais, escritos DEPOIS de ler uma amostra das questoes que a
taxonomia inicial nao classificou.

Ficam separados de propósito: a taxonomia base foi escrita a partir do edital
(a priori) e esta aqui foi ajustada olhando as provas (a posteriori). Manter as
duas separadas deixa visivel o quanto do resultado depende de ajuste.

Novos topicos "FORA" cobrem materia que aparece em provas de OUTROS cargos e
nao cai em Jaguaribe — existem para nao contaminar o ranking.
"""

REFORCO = {
    "PORT - Interpretacao e compreensao de texto": [
        r"no texto|do texto\b", r"o autor (afirma|defende|utiliza|emprega|constr[óo]i)",
        r"no trecho|o trecho", r"par[áa]grafo", r"a express[ãa]o .{0,30}(significa|indica|refere)",
        r"leitura do texto", r"de acordo com o (autor|excerto|fragmento)",
        r"organiza[çc][ãa]o argumentativa|argumenta[çc][ãa]o do texto",
        r"rela[çc][ãa]o estabelecida no texto",
    ],
    "PORT - Coesao e coerencia": [
        r"o termo destacado .{0,20}refere-se", r"refere-se a\b", r"reto?mad[ao] (o|a|pelo)",
        r"elemento (de liga[çc][ãa]o|referencial)", r"anafor|cataf[óo]r",
    ],
    "PORT - Sintaxe: termos da oracao e periodo": [
        r"\bsujeito\b", r"\bpredicado\b", r"\bora[çc][ãa]o\b", r"\bora[çc][õo]es\b",
        r"termo(s)? da ora[çc][ãa]o", r"an[áa]lise sint[áa]tica", r"senten[çc]a",
    ],
    "PORT - Classes de palavras e morfologia": [
        r"\bverbo\b", r"\bpronome\b", r"locu[çc][ãa]o (verbal|adjetiva|adverbial)",
        r"prefixo|sufixo|radical", r"forma[çc][ãa]o de palavras",
    ],
    "PORT - Semantica e sentido dos vocabulos": [
        r"sentido (da palavra|do termo|da express[ãa]o)", r"pode ser substitu[íi]d",
        r"\bsin[ôo]n[ií]m|\bant[ôo]n[ií]m",
    ],
    "INFO - Nuvem e hardware": [
        r"\bnuvem\b", r"\bNIST\b", r"autosservi[çc]o sob demanda",
        r"placa[- ]m[ãa]e|dispositivo de (entrada|sa[íi]da)", r"bit\b|\bbyte\b",
    ],
    "INFO - Aplicativos de escritorio": [
        r"documento do Word|arquivo \.docx|\.xlsx|\.pptx", r"apresenta[çc][ãa]o de slides",
        r"classificar|filtrar .{0,15}dados", r"mala direta",
    ],
    "INFO - Internet, redes e navegadores": [
        r"\bsite\b|\bweb\b", r"prot[óo]colo", r"servidor .{0,15}(web|de arquivos)",
        r"aba an[ôo]nima|hist[óo]rico de navega[çc][ãa]o", r"\bdownload\b|\bupload\b",
    ],
    "INFO - Sistema operacional e arquivos": [
        r"NTFS|ext4|FAT32", r"permiss[õo]es de (arquivo|acesso)",
        r"gerenciador de arquivos", r"extens[ãa]o de arquivo", r"lixeira",
    ],
    "MAT - Raciocinio logico": [
        r"se .{0,40}, ent[ãa]o", r"todos? os .{0,20} s[ãa]o", r"nenhum .{0,20} [ée]",
        r"proposi[çc][õo]es", r"valor l[óo]gico", r"conectivo l[óo]gico",
        r"pr[óo]ximo (termo|n[úu]mero) da sequ[êe]ncia",
    ],
    "MAT - Porcentagem, regra de tres e problemas": [
        r"quantos? reais|R\$ ?\d", r"quantia|valor total", r"dividir .{0,20}igualmente",
        r"velocidade m[ée]dia .{0,20}(km|percorr)", r"quantos? (dias|horas|minutos) .{0,25}(levar|gastar)",
    ],
    # ---- CTB: enunciados em forma de caso concreto ----
    "CTB - Infracoes e penalidades": [
        r"cometeu infra[çc][ãa]o", r"ser[áa] (autuado|multado|penalizado)",
        r"conduzir .{0,40}(sem|com) .{0,30}(cinto|capacete|habilita)",
        r"transitar em velocidade superior", r"derramand|poluic|polui[çc][ãa]o .{0,20}via",
        r"\bUFIR\b|valor da multa",
    ],
    "CTB - Normas de circulacao e conduta": [
        r"conduzir o ve[íi]culo", r"condutor .{0,30}(dever[áa]|deve|est[áa] obrigado)",
        r"\bvia p[úu]blica\b", r"rodovia|via urbana", r"sentido (da via|de circula[çc][ãa]o)",
        r"parada obrigat[óo]ria|dar passagem",
    ],
    "CTB - Sistema Nacional de Transito": [
        r"[óo]rg[ãa]os? e entidades .{0,40}tr[âa]nsito", r"autoridade de tr[âa]nsito",
        r"compet[êe]ncia .{0,40}(DETRAN|munic[íi]pio)",
        r"integram? o Sistema Nacional",
    ],
    # ---- Direito: casos concretos ----
    "PENAL - Crimes contra a Administracao Publica": [
        r"servidor .{0,60}(apropriar|retira|subtrai|desvi)",
        r"em raz[ãa]o do cargo", r"vantagem indevida", r"\bcofre\b .{0,30}(p[úu]blico|autarquia)",
    ],
    "D.CONST - Principios fundamentais (arts. 1o-4o)": [
        r"[Aa]rt(igo)?s?\.? ?1[ºo°]? a 4[ºo°]? da Constitui", r"Rep[úu]blica Federativa do Brasil",
        r"uni[ãa]o indissol[úu]vel", r"Estado Democr[áa]tico de Direito",
    ],
    "D.CONST - Direitos e garantias fundamentais (art. 5o)": [
        r"assist[êe]ncia religiosa", r"liberdade de (consci[êe]ncia|cren[çc]a|express[ãa]o|locomo[çc][ãa]o)",
        r"direito fundamental", r"\bdevido processo legal\b|\bcontradit[óo]rio\b|ampla defesa",
        r"presun[çc][ãa]o de inoc[êe]ncia",
    ],
    "D.ADM - Servidores, cargo e funcao": [
        r"\bexonera[çc][ãa]o\b|\bdemiss[ãa]o\b", r"provimento de cargo", r"vencimento|remunera[çc][ãa]o do servidor",
        r"direito de greve", r"aposentadoria do servidor",
    ],
    # ---- Materia que NAO cai em Jaguaribe ----
    "FORA - Pessoa com deficiencia (LBI) e inclusao": [
        r"\bLBI\b|13\.146", r"pessoa com defici[êe]ncia", r"acessibilidade",
        r"atendimento educacional especializado", r"inclus[ãa]o escolar",
    ],
    "FORA - Meio ambiente e urbanismo": [
        r"[áa]rea de preserva[çc][ãa]o permanente|\bAPP\b", r"c[óo]digo florestal",
        r"\bZoneamento\b|plano diretor", r"licen[çc]a ambiental", r"recursos h[íi]dricos",
        r"fiscaliza[çc][ãa]o (ambiental|urban)",
    ],
    "FORA - Atendimento ao publico e comportamento organizacional": [
        r"atendimento ao p[úu]blico", r"escuta (ativa|emp[áa]tica)",
        r"rela[çc][õo]es interpessoais", r"comunica[çc][ãa]o (organizacional|institucional)",
        r"trabalho em equipe", r"qualidade no atendimento",
    ],
    "FORA - Saude, meio ambiente e outros especificos": [
        r"agente de endemias|combate [àa]s? endemias", r"visita domiciliar",
        r"imuniza[çc][ãa]o|vacina", r"epidemiolog",
    ],
    "FORA - Atualidades, historia e geografia": [
        r"economia (de|do munic[íi]pio)", r"setor (terci[áa]rio|prim[áa]rio|secund[áa]rio)",
        r"turismo", r"aspectos? (hist[óo]ricos?|geogr[áa]ficos?)", r"limita-se ao norte|faz fronteira",
    ],
}
