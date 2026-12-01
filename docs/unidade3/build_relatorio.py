# -*- coding: utf-8 -*-
"""Gera o relatório da Atividade da Unidade 3 (pipeline de pré-processamento) em PDF, formato ABNT.

Uso: python3 pipeline_vibracao.py && python3 build_relatorio.py
Requer Node + Playwright/Chromium, pypdf e reportlab (os mesmos do documento de especificação).
Saída: Relatorio_Unidade3_Preprocessamento_Filipe_Demarque.pdf
"""
import io
import json
import os
import re
import subprocess
import sys

from pypdf import PdfReader, PdfWriter
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', 'relatorio'))
from build import CSS, mapa_paginas  # noqa: E402  (mesmo estilo ABNT do documento de especificação)

SAIDA = os.path.join(AQUI, 'Relatorio_Unidade3_Preprocessamento_Filipe_Demarque.pdf')
RENDER = os.path.join(AQUI, '..', 'relatorio', 'render.js')
A = json.load(open(os.path.join(AQUI, 'saida', 'auditoria.json'), encoding='utf-8'))
E = {e['etapa']: e for e in A['etapas']}
P = A['parametros']

AUTOR = 'Filipe da Silva Demarque'
TITULO = 'SENTINELA POMBA'
SUBTITULO = 'pipeline de pré-processamento de dados de um sensor de vibração industrial'


def br(x, casas=2):
    return f'{x:.{casas}f}'.replace('.', ',')


def mil(n):
    return f'{n:,}'.replace(',', '.')


# --------------------------------------------------------------------------- números da execução
ev_real = next(e for e in A['eventos'] if e['classe'] == 'falha_real')
ev_tend = next(e for e in A['eventos'] if e['classe'] == 'tendencia_degradacao')
ev_ind = [e for e in A['eventos'] if e['classe'] == 'indeterminado']
n_art = E['6_classificacao_picos']['por_classe'].get('artefato', 0)
gab = E['6b_validacao_gabarito']
falt = E['8_faltantes']
reg = E['4_segmentacao_regime']['segundos_por_regime']
pz = E['10_11_features_padronizacao']['parametros']
zonas = E['10_11_features_padronizacao']['zonas_iso']

CMP = E['8b_comparacao_imputacao']
CM = CMP['metodos']
ORD = CMP['ordem_etapas']


def rm(m, L):
    return br(CM[m][str(L)]['rmse'])


FIGURAS = [
    ('fluxo', 'Pipeline de pré-processamento proposto', 'Elaborado pelo autor.'),
    ('dia', 'Sinal de vibração de um dia: bruto e tratado, com os regimes de operação', 'Elaborado pelo autor, com dados simulados.'),
    ('pico', 'Outlier por erro (artefato) × outlier natural (falha real)', 'Elaborado pelo autor, com dados simulados.'),
    ('lacuna', 'Tratamento de lacunas conforme a duração', 'Elaborado pelo autor, com dados simulados.'),
    ('imput', 'Erro de cada método de imputação por tamanho de lacuna', 'Elaborado pelo autor, com dados simulados.'),
    ('espectro', 'Densidade espectral de potência antes e depois da filtragem', 'Elaborado pelo autor, com dados simulados.'),
    ('padron', 'RMS em unidade física × padronização robusta por regime', 'Elaborado pelo autor, com dados simulados.'),
]
QUADROS = [
    ('aplic', 'O mesmo dado, objetivos diferentes'),
    ('dimensoes', 'Dimensões de qualidade e etapas que as tratam'),
    ('etapas', 'Resumo das etapas do pipeline'),
    ('mapa', 'Correspondência com a pipeline de sete etapas do material da unidade'),
    ('testes', 'Testes para decidir se um outlier é natural (falha real) ou por erro'),
    ('lacunas', 'Política de tratamento de dados faltantes'),
    ('filtros', 'Técnicas de filtragem consideradas'),
    ('normal', 'Quando normalizar ou padronizar'),
    ('erros', 'Erros a evitar e como o pipeline os evita'),
    ('colunas', 'Colunas preservadas por amostra para auditoria'),
]
TABELAS = [
    ('dados', 'Características do conjunto de dados simulado'),
    ('imput', 'RMSE (mm/s) dos métodos de imputação por tamanho de lacuna'),
    ('resultado', 'Resultado de cada etapa na execução de referência'),
]
SUMARIO = [
    (1, '1 INTRODUÇÃO'),
    (1, '2 CONHECER OS DADOS'),
    (2, '2.1 O QUE SIGNIFICA “UMA MEDIÇÃO POR SEGUNDO”'),
    (2, '2.2 CONJUNTO DE DADOS USADO PARA DEMONSTRAÇÃO'),
    (2, '2.3 OBJETIVO DA APLICAÇÃO E QUALIDADE DOS DADOS'),
    (1, '3 VISÃO GERAL DO PIPELINE'),
    (1, '4 ETAPAS DO PRÉ-PROCESSAMENTO'),
    (2, '4.1 INGESTÃO E PRESERVAÇÃO DO DADO BRUTO'),
    (2, '4.2 VALIDAÇÃO ESTRUTURAL E GRADE TEMPORAL'),
    (2, '4.3 VALIDADE: LIMITES FÍSICOS E OPERACIONAIS'),
    (2, '4.4 SEGMENTAÇÃO POR REGIME DE OPERAÇÃO'),
    (2, '4.5 IDENTIFICAÇÃO DE POSSÍVEIS OUTLIERS'),
    (2, '4.6 OUTLIER NATURAL OU POR ERRO: FALHA REAL OU RUÍDO'),
    (2, '4.7 TRATAMENTO DOS DADOS FALTANTES'),
    (2, '4.8 FILTRAGEM DO RUÍDO DE ALTA FREQUÊNCIA'),
    (2, '4.9 EXTRAÇÃO DE ATRIBUTOS POR JANELA'),
    (2, '4.10 NORMALIZAÇÃO OU PADRONIZAÇÃO'),
    (1, '5 AUDITORIA E RASTREABILIDADE DO TRATAMENTO'),
    (1, '6 VALIDAÇÃO DO RESULTADO'),
    (1, '7 CONSIDERAÇÕES FINAIS'),
    (0, 'REFERÊNCIAS'),
]

CAPA = f'''
<section class="capa">
  <div class="topo">
    <p>UNIVERSIDADE FEDERAL DE JUIZ DE FORA</p>
    <p>INSTITUTO DE CIÊNCIAS EXATAS</p>
    <p>DEPARTAMENTO DE CIÊNCIA DA COMPUTAÇÃO</p>
  </div>
  <p class="autor">{AUTOR.upper()}</p>
  <div class="titulo"><p><b>{TITULO}:</b> {SUBTITULO}</p></div>
  <div class="rodape-capa"><p>Juiz de Fora</p><p>2026</p></div>
</section>
<section class="rosto">
  <p class="autor">{AUTOR.upper()}</p>
  <div class="titulo"><p><b>{TITULO}:</b> {SUBTITULO}</p></div>
  <div class="natureza">
    <p>Relatório apresentado à disciplina Análise de Dados de Dispositivos IoT e de Sensores (1322010-2025.3-A), do
    Departamento de Ciência da Computação da Universidade Federal de Juiz de Fora, como requisito parcial de avaliação
    da Atividade da Unidade 3 – Pré-processamento de dados de sensores.</p>
    <p>Docente: Luciana Conceição Dias Campos.</p>
  </div>
  <div class="rodape-capa"><p>Juiz de Fora</p><p>2026</p></div>
</section>
'''

RESUMO = f'''
<section class="pre">
<h1 class="sem-numero">RESUMO</h1>
<p class="resumo">Este relatório propõe e demonstra um pipeline de pré-processamento para os dados de um sensor de
vibração que monitora uma máquina industrial. O sensor entrega uma medição por segundo e apresenta cerca de 2% de valores
ausentes, picos extremamente elevados, ruído de alta frequência e diferentes regimes de operação. A proposta segue a
pipeline de sete etapas do material da Unidade 3 (conhecer os dados, verificar a estrutura, verificar a validade, tratar
faltantes, tratar ruído e outliers, transformar escalas e validar o resultado). Ela antecipa o tratamento dos outliers
em relação ao dos faltantes, porque picos espúrios contaminam a imputação, e explicita a dependência do contexto
operacional. Os outliers são identificados pelo filtro de Hampel dentro de cada regime. Cada outlier é então
classificado como natural (falha real), por erro (artefato) ou indeterminado, por quatro testes: persistência,
corroboração por sensor redundante, plausibilidade física e contexto operacional. As lacunas são tratadas conforme a
duração, depois que se verifica se a ausência é aleatória. O ruído é atenuado por um filtro passa-baixa de fase zero.
A padronização é robusta, feita por regime e ajustada só no período de treino, e é usada apenas em modelos. Os alarmes
permanecem em mm/s, comparáveis à ISO 10816. Nenhum valor é sobrescrito: cada amostra guarda o valor original, uma marca
de qualidade e o método aplicado, e cada execução registra parâmetros, versão do código e <i>hashes</i>. O pipeline foi
implementado em Python e aplicado a um dia de dados simulados com gabarito conhecido. Ele identificou todos os
{gab['artefatos_verdadeiros']} pontos espúrios injetados, preservou o impacto real de {ev_real['duracao_s']} s e detectou
a degradação lenta do mancal. Uma comparação de oito métodos de imputação confirmou a interpolação linear para lacunas
curtas e mostrou que splines e polinômios divergem em lacunas longas.</p>
<p class="palavras"><b>Palavras-chave:</b> internet das coisas; pré-processamento; monitoramento de vibração; detecção de
outliers; dados faltantes; auditoria de dados.</p>
</section>
'''


def fig(k, arq, larg='100%'):
    return (f'<figure class="ilus"><h6 class="legenda">Figura {{{{fig:{k}}}}} – {{{{figt:{k}}}}}</h6>'
            f'<div class="ilus-corpo" style="width:{larg}"><img src="saida/{arq}"></div>'
            f'<p class="fonte">Fonte: {{{{figf:{k}}}}}</p></figure>')


def quadro(k, cab, linhas, larguras, fonte='Elaborado pelo autor.'):
    cols = ''.join(f'<col style="width:{w}">' for w in larguras)
    th = ''.join(f'<th>{c}</th>' for c in cab)
    tr = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in ln) + '</tr>' for ln in linhas)
    return (f'<div class="quadro"><h6 class="legenda">Quadro {{{{qua:{k}}}}} – {{{{quat:{k}}}}}</h6>'
            f'<table class="q"><colgroup>{cols}</colgroup><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'
            f'<p class="fonte">Fonte: {fonte}</p></div>')


def tabela(k, cab, linhas, larguras, fonte='Elaborado pelo autor, a partir de <code>saida/auditoria.json</code>.'):
    cols = ''.join(f'<col style="width:{w}">' for w in larguras)
    th = ''.join(f'<th>{c}</th>' for c in cab)
    tr = ''.join('<tr>' + ''.join(f'<td style="text-align:{"left" if i == 0 else "center"}">{c}</td>' for i, c in enumerate(ln)) + '</tr>' for ln in linhas)
    return (f'<div class="quadro"><h6 class="legenda">Tabela {{{{tab:{k}}}}} – {{{{tabt:{k}}}}}</h6>'
            f'<table class="t"><colgroup>{cols}</colgroup><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'
            f'<p class="fonte">Fonte: {fonte}</p></div>')


# Diagrama do fluxo (SVG em linhas de 4 caixas, leitura em “S”)
def diagrama():
    etapas = ['1 Ingestão e bruto imutável', '2 Validação estrutural e grade 1 Hz', '3 Validade: limites físicos',
              '4 Segmentação por regime', '5 Outliers (Hampel por regime)', '6 Outlier natural × por erro',
              '7 Remoção dos artefatos', '8 Imputação de lacunas', '9 Filtro passa-baixa',
              '10 Atributos por janela', '11 Padronização (só p/ modelos)', 'Validação, alarmes e modelos']
    W, H, gx, gy, x0, y0 = 150, 46, 22, 34, 6, 6
    s = []
    for i, t in enumerate(etapas):
        lin, col = divmod(i, 4)
        if lin % 2 == 1:
            col = 3 - col
        x, y = x0 + col * (W + gx), y0 + lin * (H + gy)
        destaque = i in (5, 11)
        s.append(f'<rect x="{x}" y="{y}" width="{W}" height="{H}" rx="4" fill="{"#e8eef5" if not destaque else "#fbe9e7"}" stroke="#000" stroke-width="0.8"/>')
        palavras, l1, l2 = t.split(' '), '', ''
        for w in palavras:
            if len(l1 + ' ' + w) <= 22 and not l2:
                l1 = (l1 + ' ' + w).strip()
            else:
                l2 = (l2 + ' ' + w).strip()
        yy = y + (H / 2 + 4 if not l2 else H / 2 - 3)
        s.append(f'<text x="{x + W / 2}" y="{yy}" text-anchor="middle" font-size="10.5">{l1}</text>')
        if l2:
            s.append(f'<text x="{x + W / 2}" y="{yy + 13}" text-anchor="middle" font-size="10.5">{l2}</text>')
        if i < len(etapas) - 1:
            nl, nc = divmod(i + 1, 4)
            if nl == lin:
                d = 1 if lin % 2 == 0 else -1
                xa = x + (W if d == 1 else 0)
                s.append(f'<line x1="{xa}" y1="{y + H / 2}" x2="{xa + d * (gx - 3)}" y2="{y + H / 2}" stroke="#000" marker-end="url(#seta)"/>')
            else:
                s.append(f'<line x1="{x + W / 2}" y1="{y + H}" x2="{x + W / 2}" y2="{y + H + gy - 3}" stroke="#000" marker-end="url(#seta)"/>')
    yt = y0 + 3 * (H + gy) - 6
    s.append(f'<rect x="{x0}" y="{yt}" width="{4 * W + 3 * gx}" height="26" fill="none" stroke="#000" stroke-dasharray="4 3" stroke-width="0.8"/>')
    s.append(f'<text x="{x0 + (4 * W + 3 * gx) / 2}" y="{yt + 17}" text-anchor="middle" font-size="10.5">Trilha de auditoria em todas as etapas: valor original + marca de qualidade + método + parâmetros + versão + <tspan font-style="italic">hash</tspan></text>')
    largura, altura = x0 * 2 + 4 * W + 3 * gx, yt + 32
    return (f'<figure class="ilus"><h6 class="legenda">Figura {{{{fig:fluxo}}}} – {{{{figt:fluxo}}}}</h6><div class="ilus-corpo">'
            f'<svg class="diag" viewBox="0 0 {largura} {altura}" font-family="Liberation Sans, Arial, sans-serif">'
            '<defs><marker id="seta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
            '<path d="M0,0 L10,5 L0,10 z"/></marker></defs>' + ''.join(s) +
            '</svg></div><p class="fonte">Fonte: {{figf:fluxo}}</p></figure>')


RA = ev_real
LOG_EXEMPLO = json.dumps({k: RA[k] for k in ('inicio', 'fim', 'duracao_s', 'pico_mm_s', 'excesso_principal',
                                             'excesso_redundante', 'delta_temp_c', 'testes', 'classe', 'regime')},
                         ensure_ascii=False, indent=1)
NOMES_IMP = {'media_global': 'Média global', 'media_regime': 'Média do regime', 'mediana_global': 'Mediana global',
             'locf': 'LOCF', 'nocb': 'NOCB', 'linear': 'Interpolação linear', 'spline_cubica': 'Spline cúbica',
             'polinomio_grau9': 'Polinômio de grau 9'}
LINHAS_IMP = [[NOMES_IMP[m]] + [br(CM[m][L]['rmse']) for L in ('1', '5', '30', '120')]
              + [br(CM[m]['120']['razao_desvio']) if CM[m]['120']['razao_desvio'] is not None else '—'] for m in NOMES_IMP]
MATERIAL = 'UFJF, [2025]'

CORPO = f'''
<section class="secao">
<h1>1 INTRODUÇÃO</h1>
<p>Dados de sensores IoT raramente chegam prontos para análise. Perdas de pacote, interferência eletromagnética,
saturação do conversor, retransmissões e mudanças no modo de operação do equipamento introduzem lacunas, valores
espúrios e variações que não refletem o fenômeno medido. Sem tratamento, vale o princípio <i>garbage in, garbage out</i>:
qualquer análise ou modelo herda e amplifica os defeitos da aquisição ({MATERIAL}). O tratamento mal feito também é
perigoso, porque um filtro agressivo ou uma remoção automática de outliers pode apagar justamente o sinal da falha. O
material da unidade resume o objetivo em uma frase, que orienta todo este relatório: pré-processar dados de sensores
significa melhorar sua qualidade sem perder a informação que representa o fenômeno real.</p>
<p>Este relatório responde à Atividade da Unidade 3. O cenário é um sistema IoT que monitora uma máquina industrial por
meio de um sensor de vibração com as seguintes características: medições por segundo; aproximadamente 2% de valores
ausentes; alguns picos extremamente elevados; ruído de alta frequência; e diferentes períodos de operação da máquina.
O objetivo é propor uma sequência de pré-processamento e justificar como tratar os dados faltantes, como identificar
outliers, que filtragem usar, como verificar se um pico é falha real ou ruído, se é necessário normalizar ou padronizar
e quais informações preservar para auditoria.</p>
<p>A proposta parte da pipeline de sete etapas apresentada no material da unidade ({MATERIAL}) e a detalha para este
sensor. Ela também não ficou só no texto: o pipeline foi implementado em Python com NumPy, pandas e SciPy (VIRTANEN <i>et al.</i>, 2020)
(<code>docs/unidade3/pipeline_vibracao.py</code>) e
executado sobre um dia de dados simulados que reproduzem as cinco características do enunciado e cujo gabarito é
conhecido. Assim, as decisões vêm acompanhadas de figuras e números reais, inclusive uma comparação objetiva de oito
métodos de imputação. A abordagem é a mesma do saneamento já usado no protótipo Sentinela Pomba: a regra R8 coloca em
quarentena leituras nulas, fora de faixa ou com saltos impossíveis, e a regra R5 usa o limiar de vibração de 7,1 mm/s da
ISO 10816 na instrumentação das comportas.</p>
</section>

<section class="secao">
<h1>2 CONHECER OS DADOS</h1>
<p>A primeira etapa da pipeline do material é conhecer os dados: sensor, variável, unidade, frequência, faixa esperada,
localização, período e contexto ({MATERIAL}; AGGARWAL, 2013). Esta seção faz esse levantamento e define o objetivo da aplicação, que
determina o que é “dado de qualidade”.</p>
<h2>2.1 O QUE SIGNIFICA “UMA MEDIÇÃO POR SEGUNDO”</h2>
<p>Um acelerômetro de monitoramento de condição amostra a forma de onda em kHz, pois as frequências de defeito de
rolamentos e engrenagens ficam nessa faixa (RANDALL, 2011). Um sensor IoT que publica uma medição por segundo,
portanto, não transmite a forma de onda. Ele transmite um indicador já calculado no dispositivo de borda (<i>edge</i>),
tipicamente a velocidade de vibração RMS em mm/s na banda de 10 Hz a 1 kHz, que é a grandeza avaliada pela ISO 10816.
Este relatório adota essa premissa, com duas consequências práticas:</p>
<ol class="alinea">
<li>a frequência de amostragem da série é <i>f<sub>s</sub></i> = 1 Hz e a frequência de Nyquist é 0,5 Hz. O “ruído de
alta frequência” desta série é a flutuação de um segundo para o outro (entre aproximadamente 0,05 Hz e 0,5 Hz), e não
o ruído em kHz do acelerômetro, que já foi integrado no cálculo do RMS;</li>
<li>o diagnóstico espectral fino (frequências de falha de rolamento, desbalanceamento, desalinhamento) precisa da forma de
onda e deve ser feito na borda ou sob demanda, capturando blocos brutos quando o indicador de 1 Hz sair do normal.
O pré-processamento aqui descrito atua sobre a série de 1 Hz que chega à nuvem.</li>
</ol>
<p>Em resumo: o sensor é um transmissor de vibração no mancal; a variável é a velocidade RMS; a unidade é mm/s; a
frequência é de 1 Hz; a faixa física vai de 0 a 50 mm/s (fundo de escala); e a faixa operacional segue as zonas da
ISO 10816 (seção 4.3). O contexto é dado pelo regime de operação da máquina.</p>
<h2>2.2 CONJUNTO DE DADOS USADO PARA DEMONSTRAÇÃO</h2>
<p>Para que as decisões possam ser verificadas, foi gerado um dia (86.400 s) de dados simulados com semente fixa
({A['execucao']['semente']}). Além do sensor principal, a simulação inclui três variáveis que existem em instalações
reais e que são essenciais para o diagnóstico: um segundo sensor de vibração no mesmo mancal (redundante), a corrente
do motor (que indica o regime de operação) e a temperatura do mancal. A Tabela {{{{tab:dados}}}} resume o que foi injetado.</p>
{tabela('dados', ['Característica do enunciado', 'Como foi simulada'], [
    ['Medições por segundo', '86.400 amostras de velocidade RMS (mm/s), 1 Hz, com 30 linhas duplicadas e 20 fora de ordem (retransmissão)'],
    ['≈ 2% de valores ausentes', f"{br(E['3_faixa_fisica']['pct_ausentes'])}% ausentes: perdas isoladas e 5 rajadas de 12 s a 240 s"],
    ['Picos extremamente elevados', '45 picos espúrios de 1 a 2 amostras, de 25 a 140 mm/s, apenas no sensor principal; um impacto real de 20 s (≈ 23 mm/s) nos dois sensores'],
    ['Ruído de alta frequência', 'ruído gaussiano com desvio de 0,35 mm/s com a máquina em operação'],
    ['Diferentes períodos de operação', 'parada (≈ 0,25 mm/s), carga parcial (≈ 2,2 mm/s), carga plena (≈ 3,6 mm/s) e transitórios de partida'],
    ['Falha a detectar', 'degradação de mancal entre 15h30 e 16h10, com subida gradual até ≈ 8,6 mm/s e aquecimento do mancal'],
], ['34%', '66%'], fonte='Elaborado pelo autor.')}
<p>Dados simulados não substituem dados reais de campo. Eles têm, porém, uma vantagem didática decisiva: sabe-se
exatamente o que é artefato e o que é falha, e por isso o pipeline pode ser avaliado de forma objetiva (seção 6).</p>
<h2>2.3 OBJETIVO DA APLICAÇÃO E QUALIDADE DOS DADOS</h2>
<p>O material da unidade insiste que a qualidade dos dados deve ser julgada em relação ao objetivo da aplicação, e que
isso muda a forma de tratar outliers e ruídos ({MATERIAL}). Para a mesma máquina, há pelo menos três usos, com
necessidades opostas (Quadro {{{{qua:aplic}}}}). Por isso o pipeline não produz um único “dado limpo”: ele produz
versões paralelas, todas rastreáveis ao bruto, e cada consumidor usa a sua.</p>
{quadro('aplic', ['Objetivo', 'O que é dado de qualidade', 'Consequência no pipeline'], [
    ['Alarme imediato de falha', 'Sensibilidade e velocidade. Um pico extremo, mesmo que pareça ruído, precisa ser avaliado na hora.', 'Picos nunca são descartados em silêncio; filtro causal; sinal não filtrado na detecção de eventos.'],
    ['Relatório histórico (tendência, disponibilidade)', 'Consistência ao longo de semanas. Picos isolados de 1 s só poluem.', 'Pode usar o sinal filtrado e agregado por janela, sem os artefatos.'],
    ['Treino de modelo de detecção de anomalia', 'Representar a operação real, inclusive o ruído normal.', 'Remove só os artefatos comprovados; mantém o ruído normal, para que o modelo não funcione “só em laboratório”.'],
], ['24%', '38%', '38%'])}
<p>O material também lista as dimensões de qualidade (completude, consistência, validade, exatidão, atualidade,
unicidade e coerência temporal). O Quadro {{{{qua:dimensoes}}}} mostra que etapa do pipeline verifica cada uma.</p>
{quadro('dimensoes', ['Dimensão', 'Pergunta', 'Onde é tratada'], [
    ['Completude', 'Os dados necessários estão presentes?', 'Grade de 1 s (4.2), lacunas (4.7), cobertura por janela (4.9)'],
    ['Consistência', 'Os valores obedecem às regras esperadas?', 'Coerência com o regime e com o sensor redundante (4.4, 4.6)'],
    ['Validade', 'Os valores estão dentro das condições permitidas?', 'Limites físicos e operacionais (4.3)'],
    ['Exatidão', 'A medição representa adequadamente o fenômeno?', 'Classificação de outliers (4.6), filtragem (4.8)'],
    ['Atualidade', 'O dado corresponde ao momento esperado?', 'Atraso entre medição e recepção, sensor sem transmitir (4.1, 4.7)'],
    ['Unicidade', 'Existem registros duplicados?', 'Deduplicação por dispositivo + <i>timestamp</i> (4.2)'],
    ['Coerência temporal', 'Os registros seguem uma sequência temporal adequada?', 'Ordenação, grade regular, sincronização de relógio (4.2)'],
], ['18%', '40%', '42%'], fonte=f'Elaborado pelo autor, com as dimensões de {MATERIAL}.')}
</section>

<section class="secao">
<h1>3 VISÃO GERAL DO PIPELINE</h1>
<p>A Figura {{{{fig:fluxo}}}} apresenta a sequência proposta. Mais importante do que cada técnica isoladamente é a
<b>ordem</b> das etapas, que segue quatro princípios:</p>
<ol class="alinea">
<li><b>contexto antes de estatística</b>: o regime de operação é identificado antes de qualquer estatística, porque o
“normal” de uma máquina parada (0,25 mm/s) e em carga plena (3,6 mm/s) são completamente diferentes. Um limiar
global trataria toda a operação como outlier da parada ou deixaria passar falhas na parada;</li>
<li><b>outliers antes de imputar e filtrar</b>: um pico de 140 mm/s contamina a interpolação das lacunas vizinhas e
“vaza” pelo filtro, espalhando-se por dezenas de segundos. Por isso os artefatos são removidos primeiro;</li>
<li><b>classificar antes de remover</b>: nada é descartado só por ser extremo. Um pico só é removido depois de
classificado como artefato; falhas reais e casos duvidosos são preservados;</li>
<li><b>nunca sobrescrever</b>: cada etapa grava uma nova coluna e uma marca de qualidade, e o dado bruto permanece
imutável. Isso torna todo o tratamento auditável e reversível.</li>
</ol>
{diagrama()}
<p>O Quadro {{{{qua:etapas}}}} resume cada etapa, e a seção 4 detalha e justifica cada uma.</p>
{quadro('etapas', ['Etapa', 'O que faz', 'Saída'], [
    ['1 Ingestão', 'Armazena o lote recebido sem alteração e calcula o <i>hash</i> SHA-256', 'Bruto imutável'],
    ['2 Validação estrutural', 'Ordena por tempo, remove duplicados e reindexa em grade regular de 1 s', 'Série regular com lacunas explícitas'],
    ['3 Validade', 'Marca valores nulos, negativos ou acima do fundo de escala (50 mm/s)', '<code>flag</code> = ausente / fora_faixa'],
    ['4 Regime', 'Rotula parada / partida / carga parcial / carga plena pela corrente do motor', '<code>regime</code>, <code>segmento</code>'],
    ['5 Outliers', 'Filtro de Hampel (mediana ± 4·MAD, janela 61 s) dentro de cada segmento', 'Candidatos a outlier'],
    ['6 Classificação', 'Persistência, corroboração, plausibilidade e contexto', 'falha_real / artefato / indeterminado'],
    ['7 Remoção', 'Apenas artefatos e valores fora de faixa viram lacuna', '<code>vib_limpo</code>'],
    ['8 Faltantes', 'Interpola lacunas curtas; não imputa lacunas longas nem atravessa regimes', '<code>vib_imputado</code>, <code>imputacao</code>'],
    ['9 Filtragem', 'Butterworth passa-baixa de 4ª ordem, 0,05 Hz, fase zero', '<code>vib_filtrado</code>'],
    ['10 Atributos', 'RMS, pico, fator de crista e curtose por janela de 60 s; zona ISO; alarme de tendência', 'Tabela de atributos'],
    ['11 Padronização', 'Escala robusta (mediana/IQR) por regime, só para modelos', '<code>rms_z_regime</code>'],
], ['20%', '55%', '25%'])}
<p>O Quadro {{{{qua:mapa}}}} relaciona essas etapas com a pipeline de sete etapas do material da unidade. A
correspondência é direta, com uma diferença deliberada: o material trata os faltantes (etapa 4) antes do ruído e dos
outliers (etapa 5), e aqui a ordem é invertida. O motivo está no próprio material: valores rejeitados numa etapa
anterior são uma das causas de dados faltantes, e splines são sensíveis a outliers vizinhos à lacuna. A seção 4.7
quantifica o efeito. Interpolar uma lacuna de 5 s logo após um pico espúrio, antes de removê-lo, produziu RMSE de
{br(ORD['linear']['antes'], 1)} mm/s com interpolação linear, contra {br(ORD['linear']['depois'], 2)} mm/s quando o
artefato é removido antes.</p>
{quadro('mapa', ['Etapa do material da unidade', 'Etapas deste pipeline'], [
    ['1 Conhecer os dados', 'Seção 2 (sensor, variável, unidade, frequência, faixas, contexto, objetivo)'],
    ['2 Verificar a estrutura', '1 Ingestão; 2 Validação estrutural e grade temporal'],
    ['3 Verificar a validade', '3 Limites físicos e operacionais; 4 Segmentação por regime'],
    ['5 Tratar ruído e outliers (antecipada)', '5 Detecção (Hampel); 6 Classificação natural × erro; 7 Remoção dos artefatos'],
    ['4 Tratar dados faltantes', '8 Imputação conforme a duração e o mecanismo de ausência'],
    ['5 Tratar ruído (continuação)', '9 Filtragem passa-baixa; 10 Atributos por janela'],
    ['6 Transformar escalas', '11 Padronização robusta por regime (só para modelos)'],
    ['7 Validar o resultado', 'Seção 6 (comparação com o gabarito, erros a evitar) e trilha de auditoria (seção 5)'],
], ['36%', '64%'], fonte=f'Elaborado pelo autor, com as etapas de {MATERIAL}.')}
</section>

<section class="secao">
<h1>4 ETAPAS DO PRÉ-PROCESSAMENTO</h1>
<h2>4.1 INGESTÃO E PRESERVAÇÃO DO DADO BRUTO</h2>
<p>O primeiro passo é guardar o dado bruto, ou seja, a informação registrada diretamente pelo sensor antes de qualquer
limpeza ({MATERIAL}), exatamente como chegou. Ele vai para armazenamento somente de escrita (<i>append-only</i>), com o
horário de recebimento, o identificador do dispositivo e o número de sequência. A diferença entre o horário da medição e
o de recebimento mede a atualidade do dado. Sobre o lote calcula-se um <i>hash</i> SHA-256 (na execução de referência,
<code>{E['1_ingestao']['sha256_bruto'][:16]}…</code>), que permite provar depois que o bruto não foi alterado. Todas as
etapas seguintes leem do bruto e escrevem em colunas novas. Com isso, se um parâmetro for corrigido no futuro, todo o
histórico pode ser reprocessado.</p>

<h2>4.2 VALIDAÇÃO ESTRUTURAL E GRADE TEMPORAL</h2>
<p>Em IoT, a rede não garante a ordem nem a unicidade das mensagens. Com MQTT QoS 1 (“pelo menos uma vez”), o
dispositivo retransmite quando não recebe confirmação e gera registros duplicados no mesmo instante ({MATERIAL}). A
validação estrutural ordena por carimbo de tempo e remove duplicados pela chave <code>dispositivo + timestamp +
grandeza</code>, a mesma idempotência usada na API de telemetria do Sentinela Pomba. Na execução de referência foram
encontradas {E['2_validacao_estrutural']['fora_de_ordem']} amostras fora de ordem e removidos
{E['2_validacao_estrutural']['duplicados_removidos']} duplicados.</p>
<p>Em seguida, a série é reindexada numa grade regular de 1 s. Esse passo é importante porque transforma a ausência
<i>implícita</i> (um segundo que simplesmente não aparece na tabela) em ausência <i>explícita</i> (uma linha com valor
nulo), isto é, registra que existe um <i>gap</i> temporal em vez de simplesmente ignorá-lo. Sem isso, a contagem de
faltantes fica subestimada e os filtros digitais, que pressupõem amostragem uniforme, produzem resultados errados. O
relógio do dispositivo também deve ser verificado (sincronização NTP, saltos de horário), pois um deslocamento de relógio
é indistinguível, na série, de uma lacuna seguida de duplicação.</p>

<h2>4.3 VALIDADE: LIMITES FÍSICOS E OPERACIONAIS</h2>
<p>O material distingue <b>limite físico</b> de <b>limite operacional</b> ({MATERIAL}), e essa distinção define dois
tratamentos diferentes:</p>
<ol class="alinea">
<li><b>limite físico (regra de domínio)</b>: velocidade RMS não pode ser negativa e não pode exceder o fundo de escala
do transmissor, aqui 50 mm/s. Valores fora disso são inválidos por construção: são saturação do conversor ou palavras
corrompidas. Na execução, {E['3_faixa_fisica']['fora_de_faixa']} valores receberam a marca <code>fora_faixa</code>.
Nulos receberam a marca <code>ausente</code> ({mil(E['3_faixa_fisica']['ausentes'])} amostras,
{br(E['3_faixa_fisica']['pct_ausentes'])}%). Um valor igual ao fundo de escala por vários segundos é exceção: pode ser uma
vibração real que saturou o sensor, e recebe a marca <code>saturado</code>, sem ser descartado;</li>
<li><b>limite operacional</b>: as zonas da ISO 10816-1 para máquinas de classe II (A até 2,8 mm/s; B até 7,1 mm/s;
C até 11,2 mm/s; D acima) dizem o que é aceitável para operar. Um valor na zona D é <i>válido</i> como medição e
<i>crítico</i> como condição. Ele é preservado e gera alarme, nunca é removido.</li>
</ol>
<p>Entre as opções de tratamento citadas no material (remoção, correção quando se conhece o erro, limitação ou
winsorização, e manutenção com marcação), o pipeline usa só duas: marcar e, quando comprovadamente artefato, transformar
em lacuna. A <b>winsorização</b>, que substitui o valor pelo limite da faixa, foi descartada para este sensor. Ela
transformaria um pico espúrio de 140 mm/s em 50 mm/s, ainda um valor absurdo e agora com aparência de legítimo. E, se
aplicada à zona operacional, “cortaria” justamente a vibração de uma falha. A <b>correção</b> só seria possível com um
erro sistemático conhecido (por exemplo, ganho errado de calibração), que não é o caso.</p>

<h2>4.4 SEGMENTAÇÃO POR REGIME DE OPERAÇÃO</h2>
<p>A máquina passa por períodos de parada, carga parcial e carga plena, e cada período tem nível e dispersão de vibração
próprios. Na Figura {{{{fig:dia}}}}, os regimes aparecem como faixas coloridas. O regime é obtido de uma variável de
contexto independente da vibração, a corrente do motor: abaixo de 2 A, parada; até 45 A, carga parcial; acima disso,
carga plena. Os {P['transicao_s']} s seguintes a cada partida são rotulados como transição, porque a máquina atravessa
frequências de ressonância e vibra mais de forma normal e esperada. Uma mediana móvel de 31 s sobre o rótulo evita que o
pico de corrente de partida crie regimes espúrios de poucos segundos. Quando não houver corrente disponível, o regime
pode vir do sistema supervisório (SCADA/CLP), da rotação ou, em último caso, de um agrupamento (<i>k-means</i>) sobre o
nível de vibração.</p>
<p>O resultado foi {E['4_segmentacao_regime']['segmentos']} segmentos: {mil(reg['parada'])} s parada,
{mil(reg['carga parcial'])} s em carga parcial, {mil(reg['carga plena'])} s em carga plena e {reg['partida/transição']} s
de transição. <b>Todas as estatísticas seguintes (mediana, MAD, interpolação, padronização) são calculadas dentro de cada
segmento.</b></p>
{fig('dia', 'f1_dia_bruto_tratado.png')}

<h2>4.5 IDENTIFICAÇÃO DE POSSÍVEIS OUTLIERS</h2>
<p>O material apresenta três famílias de detecção para séries de sensores ({MATERIAL}): <b>regras de domínio</b>
(faixas físicas, já aplicadas na seção 4.3); <b>métodos estatísticos</b> (<i>z-score</i> com |z| &gt; 3 e a regra do
IQR de Tukey, com limites Q1 − 1,5·IQR e Q3 + 1,5·IQR (TUKEY, 1977; HAN; KAMBER; PEI, 2012)); e <b>métodos temporais</b>, que procuram saltos
incompatíveis com a inércia física do fenômeno. Para este sensor, os métodos estatísticos <i>globais</i> falham, por
dois motivos:</p>
<ol class="alinea">
<li><b><i>z-score</i> global (média ± 3σ)</b>: a média e o desvio-padrão são eles próprios inflados pelos picos de
140 mm/s. É o efeito de mascaramento: os outliers aumentam σ e deixam de parecer outliers. O material mostra o mesmo
efeito com a série 10, 11, 10, 12, 11, 10, 1000. Além disso, uma média global mistura os regimes;</li>
<li><b>IQR global</b>: é robusto aos picos, mas, com três regimes, marcaria a carga plena inteira como outlier da
parada.</li>
</ol>
<p>A solução é combinar as famílias estatística e temporal com o <b>filtro de Hampel</b>, também apresentado no
material, aplicado <b>dentro de cada regime</b> (HAMPEL, 1974; PEARSON, 2002). Para cada amostra, calcula-se a mediana e o
desvio absoluto mediano (MAD) numa janela móvel centrada de {P['hampel_janela_s']} s, dentro do segmento de regime. A
amostra é candidata a outlier quando</p>
<pre class="codigo">x(t) − mediana(t)  >  k · 1,4826 · MAD(t),     com k = {br(P['hampel_k'], 1)}</pre>
<p>O fator 1,4826 faz o MAD estimar o desvio-padrão quando o ruído é gaussiano (IGLEWICZ; HOAGLIN, 1993); na prática,
é um <i>z-score</i> robusto e local. Mediana e MAD têm ponto de ruptura de 50%, ou seja, ignoram os picos. A janela
móvel acompanha variações lentas de carga, e a referência local funciona como teste temporal: um salto de 3 para
140 mm/s em 1 s se afasta da mediana dos 30 s vizinhos.</p>
<p>O teste é <b>unilateral</b>: interessam excessos de vibração. Quedas pontuais são ruído e permanecem no sinal (uma
queda sustentada até zero com a máquina ligada indicaria sensor solto, e esse é outro teste, de “sinal congelado ou
nulo”). O limiar k = 4 equilibra sensibilidade e falsos positivos: com ruído gaussiano, a probabilidade de uma amostra
normal ultrapassar 4σ é da ordem de 3·10<sup>−5</sup>. O Hampel marcou {E['5_outliers_hampel']['candidatos']} amostras
candidatas. Como diz o material, <b>outlier não significa automaticamente erro</b>, e ser candidato não significa ser
removido: a decisão é da etapa seguinte.</p>
<p>O filtro de Hampel detecta mudanças <i>abruptas</i>. Uma degradação lenta, como a de 15h30 (Figura {{{{fig:dia}}}}),
é absorvida pela mediana móvel e não aparece como outlier. Isso é desejável: degradação não é ruído e não deve ser
removida. Ela é detectada mais adiante, no nível dos atributos (seção 4.9).</p>

<h2>4.6 OUTLIER NATURAL OU POR ERRO: FALHA REAL OU RUÍDO</h2>
<p>O material divide os outliers em <b>naturais</b> (legítimos: dados reais de eventos raros ou extremos) e <b>por
erro</b> (artificiais: fruto de falhas, que precisam ser corrigidos ou eliminados), e lembra que essa distinção “separa
um alarme falso de uma descoberta crítica” ({MATERIAL}). Num sensor de vibração, um salto pode ser exatamente um
rolamento quebrando. Por isso a regra é perguntar primeiro ao fenômeno se aquele valor é fisicamente possível, e só
depois à estatística. Apagar um outlier natural esconde uma falha; manter um outlier por erro gera alarme falso. Os
candidatos contíguos (separados por até 2 s) são agrupados em eventos, e cada evento passa pelos quatro testes do Quadro
{{{{qua:testes}}}}.</p>
{quadro('testes', ['Teste', 'Pergunta', 'Por que discrimina'], [
    ['Persistência', f"O excesso dura ≥ {P['evento_persistencia_s']} s?", 'Fenômenos mecânicos têm inércia: um impacto, um roçamento ou uma folga duram segundos. Interferência eletromagnética e erro de conversão afetam 1 ou 2 amostras.'],
    ['Corroboração', 'O sensor redundante, no mesmo mancal, sobe pelo menos 50% do excesso do principal?', 'Uma vibração real é física e aparece nos dois sensores. Um artefato de cabo, conector ou conversor é local e só aparece em um.'],
    ['Plausibilidade física', 'O valor está abaixo do fundo de escala e a taxa de subida é fisicamente possível?', 'Valores de 140 mm/s com subida e descida em 1 s, partindo de 3 mm/s, são incompatíveis com a massa da máquina.'],
    ['Contexto operacional', 'O pico ocorreu fora de uma partida e coincide com variação de corrente ou temperatura?', 'Na partida a sobrevibração é esperada. Uma falha real costuma ser acompanhada de aquecimento do mancal (Δ temperatura) ou de alteração da corrente.'],
], ['18%', '34%', '48%'])}
<p>A regra de decisão é conservadora: o evento é <b>falha real</b> (outlier natural) se for persistente, corroborado e
plausível; é <b>artefato</b> (outlier por erro) se for curto (≤ 2 s) e não corroborado; em qualquer outro caso é
<b>indeterminado</b>. Indeterminado <i>não é removido</i>: fica no sinal com uma marca e vai para revisão humana. Esse
critério assimétrico é proposital, pois em manutenção o custo de ignorar uma falha real é muito maior que o de
inspecionar um alarme duvidoso. É também a “moral da história” do material: o pré-processamento deve melhorar os dados,
não apagar a realidade.</p>
<p>A Figura {{{{fig:pico}}}} mostra os dois casos. À esquerda, um pico de mais de 70 mm/s dura 2 amostras e o sensor
redundante (laranja) não se altera: é artefato. À direita, o impacto das 08h47 dura {ev_real['duracao_s']} s, chega a
{br(ev_real['pico_mm_s'], 1)} mm/s e é acompanhado pelo redundante (excesso de {br(ev_real['excesso_redundante'], 1)} mm/s
contra {br(ev_real['excesso_principal'], 1)} mm/s no principal): é falha real e foi preservado. Dos
{E['6_classificacao_picos']['grupos']} eventos analisados, {n_art} foram classificados como artefato,
{E['6_classificacao_picos']['por_classe'].get('falha_real', 0)} como falha real e {len(ev_ind)} como indeterminado.</p>
{fig('pico', 'f2_artefato_vs_falha.png')}
<p>Quando não houver sensor redundante, a corroboração pode usar outras grandezas físicas acopladas, como temperatura do
mancal, corrente do motor, pressão do processo ou um sensor em outro mancal da mesma máquina. Também é possível solicitar
ao dispositivo de borda o bloco bruto da forma de onda daquele instante: um impacto real tem assinatura espectral
característica, enquanto um erro de transmissão não tem. Outra evidência é a repetição: um pico que reaparece na mesma
fase do ciclo do processo é provavelmente mecânico.</p>

<h2>4.7 TRATAMENTO DOS DADOS FALTANTES</h2>
<p><b>Mecanismo de ausência.</b> Depois da remoção dos artefatos (que viram lacunas), a primeira pergunta é <b>por
que</b> os dados faltam (LITTLE; RUBIN, 2019). O material distingue três casos ({MATERIAL}):</p>
<ol class="alinea">
<li><b>MCAR</b> (<i>missing completely at random</i>): a perda não depende de nada, como um pacote perdido na rede;</li>
<li><b>MAR</b> (<i>missing at random</i>): a perda depende de variáveis observadas, por exemplo um sensor que falha mais
em carga plena, regime que é conhecido;</li>
<li><b>MNAR</b> (<i>missing not at random</i>): a perda depende do próprio valor, por exemplo um sensor que desconecta
justamente sob vibração alta. É o caso mais perigoso em IoT: imputar com os vizinhos cria uma base que diz que estava
tudo normal exatamente no momento do problema.</li>
</ol>
<p>Para distinguir os casos, o pipeline mede a taxa de ausência por regime:
{', '.join(f'{k} {br(v)}%' for k, v in falt['pct_ausente_por_regime'].items())}. As taxas são próximas, o que é
compatível com MCAR. Uma taxa muito maior em um regime indicaria MAR, e a imputação teria de ser feita dentro do regime,
como já é. Lacunas concentradas logo antes de eventos ou de valores altos indicariam MNAR: nesse caso a lacuna não é
imputada, e a própria ausência vira sintoma e alarme.</p>
<p><b>A questão dos 2%.</b> O material afirma que a imputação pela média só é recomendada se a taxa de faltantes for
inferior a 5% e a perda for MCAR ({MATERIAL}). O sensor desta atividade atende às duas condições (cerca de 2% e MCAR).
Ainda assim, a média não é adotada, porque o mesmo material aponta as duas limitações que pesam aqui: a média ignora a
estrutura temporal e reduz a variabilidade. Com três regimes, a média global preenche uma lacuna da máquina parada com o
nível de carga plena, e vice-versa. A comparação a seguir quantifica isso.</p>
<p><b>Comparação dos métodos.</b> Foram sorteados 200 trechos válidos para cada tamanho de lacuna (1, 5, 30 e 120 s),
sempre dentro de um único regime e com 30 s de contexto de cada lado. Os valores foram apagados e reconstruídos com os
oito métodos do material, e cada reconstrução foi comparada com o valor que havia sido apagado. A Tabela
{{{{tab:imput}}}} traz o erro quadrático médio (RMSE). A última coluna é a razão entre o desvio-padrão do trecho imputado
e o do trecho real: o valor 1 preserva a variabilidade, 0 a elimina e valores maiores que 1 inventam oscilação.</p>
{tabela('imput', ['Método', '1 s', '5 s', '30 s', '120 s', 'Razão de desvio (120 s)'], LINHAS_IMP,
        ['30%', '12%', '12%', '12%', '12%', '22%'])}
{fig('imput', 'f6_comparacao_imputacao.png')}
<p>A Figura {{{{fig:imput}}}} mostra o mesmo resultado em escala logarítmica, e a leitura confirma o material
({MATERIAL}):</p>
<ol class="alinea">
<li><b>média e mediana globais</b> têm erro de {rm('media_global', 5)} e {rm('mediana_global', 5)} mm/s, cerca de quatro
vezes o ruído do sensor, porque misturam regimes. Fazer a média dentro do regime reduz o erro para
{rm('media_regime', 5)} mm/s, mas ele continua o dobro do da interpolação, e a razão de desvio é zero: um platô que
apaga toda a dinâmica;</li>
<li><b>LOCF e NOCB</b> são razoáveis em lacunas curtas ({rm('locf', 5)} e {rm('nocb', 5)} mm/s), mas também produzem
platôs, com razão de desvio zero. O material é explícito: o LOCF nunca deve ser usado em sensores de vibração industrial,
pois repetir o último valor ignora picos e falhas mecânicas que ocorram durante a lacuna;</li>
<li><b>interpolação linear</b> tem o menor erro e o mais estável em todos os tamanhos ({rm('linear', 1)} mm/s em 1 s;
{rm('linear', 120)} mm/s em 120 s), próximo do piso imposto pelo ruído de 0,35 mm/s. É o método indicado pelo material
para alta frequência de amostragem, variação gradual e lacunas curtas, que é exatamente este caso;</li>
<li><b>spline cúbica e polinômio de grau 9</b> passam exatamente pelos pontos ruidosos do contexto e oscilam dentro da
lacuna. A spline chega a {rm('spline_cubica', 120)} mm/s de erro em 120 s, e o polinômio a {rm('polinomio_grau9', 120)}
mm/s, com erros máximos de até {br(CM['polinomio_grau9']['120']['erro_max'], 0)} mm/s. Isso é o fenômeno de Runge
descrito no material, e é grave neste contexto: uma oscilação inventada de dezenas de mm/s dispararia alarme de zona D.
O polinômio só vence nas lacunas de 1 s e 5 s ({rm('polinomio_grau9', 1)} e {rm('polinomio_grau9', 5)} mm/s), porque o ajuste por
mínimos quadrados suaviza o ruído, mas o ganho é pequeno e o risco em lacunas maiores é enorme.</li>
</ol>
<p>A mesma comparação justifica a ordem das etapas. Em {ORD['casos']} lacunas de 5 s posicionadas logo após um pico
espúrio, interpolar <i>antes</i> de remover o artefato deu RMSE de {br(ORD['linear']['antes'], 1)} mm/s (linear) e
{br(ORD['spline_cubica']['antes'], 1)} mm/s (spline). Removendo o artefato antes, os valores caíram para
{br(ORD['linear']['depois'], 2)} e {br(ORD['spline_cubica']['depois'], 2)} mm/s. A política resultante está no Quadro
{{{{qua:lacunas}}}}.</p>
{quadro('lacunas', ['Duração da lacuna', 'Tratamento', 'Justificativa'], [
    [f"≤ {P['lacuna_curta_s']} s", 'Interpolação linear; marca <code>linear_curta</code>', 'Em poucos segundos o estado mecânico não muda. O erro medido ficou próximo do próprio ruído do sensor.'],
    [f"{P['lacuna_curta_s']} s a {P['lacuna_media_s']} s", 'Interpolação linear com marca <code>linear_media_baixa_confianca</code>', 'Permite calcular atributos de janela e aplicar o filtro, mas a janela fica sinalizada e não pode, sozinha, disparar alarme.'],
    [f"> {P['lacuna_media_s']} s", 'Não imputar; marca <code>nao_imputado</code>', 'Inventar minutos de vibração criaria uma série falsa. O gap é registrado e reportado (como a regra R7 de sensor offline do Sentinela Pomba).'],
    ['Que atravessa mudança de regime', 'Não imputar', 'Interpolar entre “parada” e “carga plena” cria uma rampa que nunca existiu.'],
    ['Suspeita de MNAR', 'Não imputar; alarme de perda de dados', 'Preencher esconderia o evento que provavelmente causou a perda.'],
], ['20%', '32%', '48%'])}
<p>Remover as linhas com falta, a primeira opção do material, foi rejeitada porque quebra a grade uniforme da qual o filtro
digital depende e esconde a existência do <i>gap</i>. Na execução de referência, {mil(falt['lacunas_curtas_amostras'])}
amostras foram interpoladas como lacuna curta, {falt['lacunas_medias_amostras']} como lacuna média e
{falt['nao_imputadas_amostras']} ficaram sem imputação (Figura {{{{fig:lacuna}}}}). Para lacunas longas, seriam possíveis
modelos mais ricos, como filtro de Kalman ou regressão sobre corrente e temperatura. Mesmo nesse caso, o valor imputado
continua marcado e nunca dispara alarme sozinho.</p>
{fig('lacuna', 'f3_lacunas.png')}

<h2>4.8 FILTRAGEM DO RUÍDO DE ALTA FREQUÊNCIA</h2>
<p>O ruído é o erro aleatório que perturba cada medição em torno do valor verdadeiro. Ele se distingue do outlier (erro
pontual e grande) e do <i>drift</i> (desvio lento de calibração) ({MATERIAL}). Num sensor de vibração, as fontes típicas
são interferência eletromagnética dos motores próximos, a resolução do conversor e vibrações de fundo do ambiente, como
uma empilhadeira passando. Ao contrário do outlier, o ruído não se remove: ele se <b>suaviza</b>, para revelar a
tendência. O Quadro {{{{qua:filtros}}}} compara as técnicas apresentadas no material para este caso.</p>
{quadro('filtros', ['Técnica', 'Comportamento neste sensor', 'Uso no pipeline'], [
    ['Média móvel', 'Boa para ruído simétrico, mas espalha um pico de 140 mm/s em um platô de 14 mm/s por 10 s, criando um falso evento “persistente”.', 'Não (só depois de remover os artefatos, e mesmo assim inferior ao Butterworth)'],
    ['Mediana móvel', 'Robusta a picos isolados, mas também achata eventos reais curtos.', 'Como referência do Hampel'],
    ['Filtro de Hampel', 'Compara cada ponto com mediana e MAD locais: detecta e isola impulsos sem tocar no resto.', '<b>Sim</b>: detecção de outliers (4.5)'],
    ['Suavização exponencial (EMA)', 'Causal, custo quase zero, adequada à borda; introduz atraso.', 'Alternativa para o tempo real'],
    ['Savitzky-Golay', 'Ajuste polinomial local; preserva a forma e a altura de picos (SAVITZKY; GOLAY, 1964).', 'Alternativa quando a forma do evento importa'],
    ['Passa-baixa Butterworth', 'Resposta plana na banda passante: não distorce o nível em mm/s comparado com a norma.', '<b>Sim</b>: suavização do ruído (fase zero offline, causal online)'],
    ['Filtro de Kalman', 'Combina um modelo físico com as medições; ótimo se houver um modelo dinâmico da máquina (KALMAN, 1960).', 'Evolução futura, fusão com o sensor redundante'],
], ['22%', '50%', '28%'], fonte=f'Elaborado pelo autor, com as técnicas de {MATERIAL}.')}
<p>O pipeline usa, portanto, dois filtros com papéis diferentes. O primeiro é o filtro de Hampel. Ele é <b>não
linear</b> e foi feito para ruído <i>impulsivo</i>. Por isso os picos espúrios são removidos <i>antes</i> da filtragem
linear. O segundo trata o ruído gaussiano de alta frequência: um <b>passa-baixa Butterworth de 4ª ordem com frequência de
corte de {br(P['filtro']['corte_hz'])} Hz</b> (período de 20 s), aplicado em fase zero (<code>filtfilt</code>, ida e
volta) (OPPENHEIM; SCHAFER, 2010). A aplicação em fase zero não atrasa o sinal, de modo que o instante de início de um
evento permanece correto. O corte em 0,05 Hz preserva tendências de minutos (degradação, mudança de carga) e remove a
flutuação de segundo a segundo. A Figura {{{{fig:espectro}}}} confirma esse comportamento: abaixo do corte o espectro é
preservado, e acima dele cai várias ordens de grandeza. O desvio-padrão da parcela removida foi de
{br(E['9_filtragem']['desvio_ruido_removido_mm_s'], 3)} mm/s. O filtro é aplicado em cada trecho contínuo, e nunca
através de uma lacuna não imputada.</p>
{fig('espectro', 'f4_espectro.png')}
<p>Três cuidados acompanham essa escolha, todos ligados ao alerta do material de que a filtragem excessiva pode remover
sinais importantes:</p>
<ol class="alinea">
<li><b>em tempo real o filtro não pode ser de fase zero</b>, porque <code>filtfilt</code> usa amostras futuras. No
monitoramento <i>online</i> usa-se a versão causal (o mesmo Butterworth em um sentido, ou uma média móvel exponencial),
aceitando alguns segundos de atraso. A versão de fase zero fica para a análise <i>offline</i> e os relatórios;</li>
<li><b>a detecção de eventos curtos é feita sobre o sinal limpo e não filtrado.</b> O passa-baixa atenua eventos de poucos
segundos, como o impacto de 20 s. Por isso o sinal filtrado é usado para visualização e tendência, e os atributos de
pico e curtose são calculados sem o passa-baixa;</li>
<li><b>a frequência de corte depende da dinâmica do processo</b> e deve ser validada com especialistas da máquina.</li>
</ol>

<h2>4.9 EXTRAÇÃO DE ATRIBUTOS POR JANELA</h2>
<p>Para análise e alarme, a série de 1 Hz é agregada em janelas de {P['janela_features_s']} s com: RMS da velocidade
(grandeza da ISO 10816), valor de pico, fator de crista (pico/RMS, sensível a impactos), curtose (sensível a impulsividade,
típica de defeitos incipientes de rolamento), temperatura e corrente médias, regime predominante e <b>cobertura</b>
(porcentagem de amostras reais na janela). Uma janela com cobertura baixa ou com amostras de baixa confiança é marcada e
não pode disparar alarme sozinha.</p>
<p>Cada janela também recebe a zona operacional da ISO 10816-1 (seção 4.3). No dia simulado:
{', '.join(f'{v} janelas na zona {k}' for k, v in zonas.items())}. As janelas na zona C correspondem à degradação do
mancal, que foi detectada por um <b>alarme de tendência</b>: RMS padronizado (seção 4.10) ≥ 3 em pelo menos 3 janelas
consecutivas. O alarme começou às {ev_tend['inicio'][11:16]}, com RMS máximo de {br(ev_tend['rms_max_mm_s'])} mm/s e
aquecimento de {br(ev_tend['delta_temp_c'], 1)} °C no mancal, o que confirma que se trata de falha real.</p>

<h2>4.10 NORMALIZAÇÃO OU PADRONIZAÇÃO</h2>
<p>Segundo o material, normalizar ou padronizar não é uma regra universal, mas uma decisão metodológica ({MATERIAL}).
A <b>normalização min-máx</b>, x' = (x − x<sub>min</sub>) / (x<sub>max</sub> − x<sub>min</sub>), comprime os dados em
[0, 1]. A <b>padronização</b>, z = (x − μ) / σ, centra a média em 0 e o desvio em 1. A versão robusta usa mediana e
intervalo interquartil, como o <i>RobustScaler</i>. A resposta depende do uso, e o pipeline guarda as duas versões
(Quadro {{{{qua:normal}}}}).</p>
{quadro('normal', ['Uso', 'Escala', 'Justificativa'], [
    ['Alarmes por limiar, comparação com ISO 10816, relatórios para a manutenção', '<b>Unidade física (mm/s), sem transformação</b>', 'Os limites da norma e a experiência do técnico estão em mm/s. Um valor transformado perde o significado físico e a comparabilidade entre máquinas.'],
    ['Modelos sensíveis à escala (KNN, <i>k-means</i>, SVM, redes neurais, PCA, regressões com regularização)', '<b>Padronização robusta por regime</b>: (x − mediana) / IQR', 'Vibração (mm/s), temperatura (°C) e corrente (A) têm escalas diferentes, e algoritmos baseados em distância seriam dominados pela variável de maior magnitude.'],
    ['Modelos baseados em árvores de decisão', '<b>Dispensável</b>', 'As divisões por limiar não dependem da escala das variáveis.'],
    ['Normalização min-máx [0, 1]', '<b>Não recomendada</b>', 'O mínimo e o máximo são definidos pelos extremos: um único pico de 140 mm/s comprimiria toda a operação normal perto de zero, como alerta o material.'],
], ['32%', '26%', '42%'])}
<p>Quatro detalhes tornam a padronização correta:</p>
<ol class="alinea">
<li><b>robusta</b>: mediana e IQR em vez de média e desvio-padrão, pelo mesmo motivo da seção 4.5;</li>
<li><b>por regime</b>: cada regime tem seus próprios parâmetros (carga parcial: mediana
{br(pz['carga parcial']['mediana'], 3)} mm/s e IQR {br(pz['carga parcial']['iqr'], 3)}; carga plena: mediana
{br(pz['carga plena']['mediana'], 3)} mm/s e IQR {br(pz['carga plena']['iqr'], 3)}). Assim, “z = 3” significa “anormal
<i>para aquele regime</i>”, e uma falha incipiente em carga parcial, ainda abaixo do limiar absoluto da norma, também
fica visível;</li>
<li><b>ajuste só no treino, sem vazamento de dados</b> (<i>data leakage</i>): os parâmetros são calculados apenas num
período de referência saudável (aqui, o início da manhã), depois congelados, versionados e aplicados ao restante. É o
procedimento <i>fit</i> no treino e <i>transform</i> na validação e no teste, exigido pelo material. Recalcular a escala
com dados que já contêm a falha “normalizaria” a própria falha. Um valor futuro acima do visto no treino simplesmente
recebe z &gt; 3, o que é correto;</li>
<li><b>ordem temporal respeitada</b>: em IoT, a divisão em treino, validação e teste deve ser cronológica (por exemplo,
70%, 15% e 15% do tempo), nunca embaralhada, porque amostras vizinhas são autocorrelacionadas. O material aponta ainda
dois vazamentos silenciosos que se aplicam a este pipeline. O primeiro é a interpolação que cruza a fronteira entre
treino e teste: as lacunas são imputadas dentro de cada conjunto. O segundo são as operações que usam o futuro, como o
NOCB e o filtro de fase zero (<code>filtfilt</code>). Para treinar um modelo que vai rodar em tempo real, os atributos
devem vir da versão causal do filtro.</li>
</ol>
<p>A Figura {{{{fig:padron}}}} compara as duas escalas. Na de cima, carga parcial e carga plena ficam em níveis
diferentes. Na de baixo, ambas oscilam em torno de zero, e a degradação das 15h30 sobe até z ≈
{br(ev_tend['z_max'], 0)}, enquanto o impacto das 08h47 aparece como um ponto isolado.</p>
{fig('padron', 'f5_padronizacao.png')}
</section>

<section class="secao">
<h1>5 AUDITORIA E RASTREABILIDADE DO TRATAMENTO</h1>
<p>Um tratamento de dados que não pode ser auditado não merece confiança, sobretudo quando dele dependem decisões de
manutenção, segurança e, eventualmente, responsabilidade contratual ou legal. O material recomenda registrar a decisão e,
quando possível, investigar a origem de cada valor discrepante ({MATERIAL}). O princípio adotado aqui é mais forte:
<b>qualquer número exibido em um painel ou alarme deve poder ser reconstituído até a leitura bruta que o originou</b>.
Para isso, cinco tipos de informação são preservados:</p>
<ol class="alinea">
<li><b>dado bruto imutável</b>: o lote exatamente como recebido, com horário de recepção, identificador do dispositivo,
número de sequência e <i>hash</i> SHA-256;</li>
<li><b>marcação por amostra</b>: em vez de sobrescrever, cada amostra carrega as colunas do Quadro {{{{qua:colunas}}}};</li>
<li><b>parâmetros e versões</b>: todos os limiares e janelas (fundo de escala, k do Hampel, janelas, frequência de corte,
limites das lacunas, parâmetros de padronização com o período em que foram ajustados), o <i>commit</i> do código
(<code>{A['execucao']['commit_codigo']}</code> na execução de referência), as versões das bibliotecas e a semente
aleatória;</li>
<li><b>registro de execução por etapa</b>: quantas amostras entraram, quantas foram marcadas, removidas ou imputadas
(Tabela {{{{tab:resultado}}}}), a taxa de ausência por regime (diagnóstico MCAR/MAR/MNAR) e o <i>hash</i> do resultado.
Assim, uma mudança brusca nessas contagens de um dia para o outro denuncia problema no sensor ou no próprio pipeline;</li>
<li><b>decisão sobre cada evento</b>: início, fim, duração, valor de pico, resultado de cada teste do Quadro
{{{{qua:testes}}}} e a classe atribuída. Eventos indeterminados guardam também quem os revisou e a decisão final.
O registro do impacto das 08h47 está abaixo.</li>
</ol>
<pre class="codigo">{LOG_EXEMPLO}</pre>
{quadro('colunas', ['Coluna', 'Conteúdo'], [
    ['<code>ts</code>', 'Carimbo de tempo na grade regular (UTC)'],
    ['<code>vib_bruto</code>', 'Valor original recebido (nunca alterado)'],
    ['<code>flag</code>', '<code>ausente</code>, <code>fora_faixa</code>, <code>pico_artefato</code>, <code>pico_falha_real</code>, <code>pico_indeterminado</code> ou vazio (válido)'],
    ['<code>regime</code>', 'Parada, transição, carga parcial ou carga plena'],
    ['<code>candidato</code>, <code>mediana_local</code>', 'Resultado e referência do teste de Hampel'],
    ['<code>vib_limpo</code>', 'Valor após remover artefatos'],
    ['<code>imputacao</code>', '<code>linear_curta</code>, <code>linear_media_baixa_confianca</code>, <code>nao_imputado</code> ou vazio'],
    ['<code>vib_imputado</code>, <code>vib_filtrado</code>', 'Valores após imputação e após filtragem'],
], ['32%', '68%'])}
<p>Os arquivos gerados pela execução de referência acompanham este relatório no repositório:
<code>saida/auditoria.json</code> (parâmetros, versões, registro de cada etapa, comparação de imputação e decisão sobre
cada evento) e <code>saida/amostra_tratada.csv</code> (uma hora de dados com todas as colunas do Quadro
{{{{qua:colunas}}}}). Por fim, o próprio pipeline é verificável: rodar <code>python3 pipeline_vibracao.py</code> com a
mesma semente reproduz os mesmos <i>hashes</i>.</p>
</section>

<section class="secao">
<h1>6 VALIDAÇÃO DO RESULTADO</h1>
<p>A última etapa da pipeline do material é perguntar se o dado tratado ainda representa adequadamente o fenômeno
original ({MATERIAL}). Com dados simulados, essa pergunta pode ser respondida de forma objetiva, porque o gabarito é
conhecido. A Tabela {{{{tab:resultado}}}} reúne as contagens registradas por etapa.</p>
{tabela('resultado', ['Etapa', 'Resultado'], [
    ['Validação estrutural', f"{E['2_validacao_estrutural']['fora_de_ordem']} fora de ordem; {E['2_validacao_estrutural']['duplicados_removidos']} duplicados removidos; {mil(E['2_validacao_estrutural']['amostras_na_grade'])} amostras na grade"],
    ['Validade', f"{mil(E['3_faixa_fisica']['ausentes'])} ausentes ({br(E['3_faixa_fisica']['pct_ausentes'])}%); {E['3_faixa_fisica']['fora_de_faixa']} acima do fundo de escala"],
    ['Segmentação', f"{E['4_segmentacao_regime']['segmentos']} segmentos em 4 regimes"],
    ['Hampel', f"{E['5_outliers_hampel']['candidatos']} amostras candidatas"],
    ['Classificação', f"{E['6_classificacao_picos']['grupos']} eventos: {n_art} artefatos, {E['6_classificacao_picos']['por_classe'].get('falha_real', 0)} falha real, {len(ev_ind)} indeterminado"],
    ['Remoção', f"{E['7_remocao_artefatos']['amostras_anuladas']} amostras anuladas"],
    ['Faltantes', f"{mil(falt['lacunas_curtas_amostras'])} interpoladas (curtas); {falt['lacunas_medias_amostras']} (médias, baixa confiança); {falt['nao_imputadas_amostras']} não imputadas"],
    ['Filtragem', f"Butterworth 4ª ordem, {br(P['filtro']['corte_hz'])} Hz, fase zero; ruído removido σ = {br(E['9_filtragem']['desvio_ruido_removido_mm_s'], 3)} mm/s"],
    ['Atributos e tendência', f"{mil(E['10_11_features_padronizacao']['janelas'])} janelas de 60 s; 1 alarme de tendência ({ev_tend['inicio'][11:16]}–{ev_tend['fim'][11:16]})"],
], ['26%', '74%'])}
<p>Em relação ao gabarito:</p>
<ol class="alinea">
<li><b>outliers por erro</b>: as {gab['artefatos_verdadeiros']} amostras espúrias injetadas (com valor recebido) foram todas
identificadas e removidas ({gab['artefatos_detectados_corretamente']} de {gab['artefatos_verdadeiros']});</li>
<li><b>outliers naturais</b>: o impacto de 20 s foi classificado como falha real e preservado integralmente, e a
degradação do mancal foi detectada pelo alarme de tendência, com confirmação térmica;</li>
<li><b>efeitos colaterais</b>: {gab['amostras_ruido_normal_marcadas_artefato']} amostras de operação normal e
{gab['amostras_falha_real_marcadas_artefato']} amostras dentro da janela de degradação foram removidas como artefato
(≈ 0,015% da série). Eram excursões isoladas do ruído gaussiano acima de 4σ, de uma única amostra e sem eco no
redundante. A remoção não afetou a detecção, porque o nível da falha é preservado pelas amostras vizinhas e pela mediana.
Houve ainda {len(ev_ind)} evento indeterminado (1 amostra, {br(ev_ind[0]['pico_mm_s'], 2) if ev_ind else '—'} mm/s, às
{ev_ind[0]['inicio'][11:19] if ev_ind else '—'}), mantido no sinal para revisão, como prevê a regra conservadora;</li>
<li><b>imputação</b>: a interpolação linear reconstruiu lacunas de até 120 s com erro próximo do próprio ruído do sensor
(seção 4.7).</li>
</ol>
<p>O material encerra com uma lista de erros frequentes no pré-processamento. O Quadro {{{{qua:erros}}}} funciona como
lista de verificação final do pipeline.</p>
{quadro('erros', ['Erro apontado no material', 'Como o pipeline evita'], [
    ['1 Apagar automaticamente todos os outliers', 'Outlier só é removido depois de classificado como erro por quatro testes; naturais e indeterminados são mantidos (4.6).'],
    ['2 Preencher todos os faltantes com a média', 'Interpolação linear só em lacunas curtas, dentro do regime; lacunas longas e suspeitas de MNAR não são imputadas (4.7).'],
    ['3 Aplicar filtragem excessiva', 'Corte em 0,05 Hz validado pelo espectro; eventos detectados no sinal não filtrado (4.8).'],
    ['4 Normalizar sem verificar a distribuição', 'Escala robusta (mediana/IQR) por regime; min-máx descartado por causa dos picos (4.10).'],
    ['5 Calcular parâmetros usando treino + teste', 'Parâmetros ajustados só no período de referência, divisão cronológica, sem imputação nem filtro de fase zero cruzando a fronteira (4.10).'],
    ['6 Ignorar o significado físico da variável', 'Limites físicos e operacionais em mm/s; alarmes na unidade da norma; spline e polinômio rejeitados por inventar oscilações fisicamente implausíveis (4.3, 4.7).'],
], ['34%', '66%'], fonte=f'Elaborado pelo autor, com a lista de erros de {MATERIAL}.')}
<p>Esses números valem para dados simulados e para os parâmetros escolhidos. Em campo, k, janelas, limiar de
persistência e frequência de corte devem ser calibrados com histórico real da máquina e validados com a equipe de
manutenção, revisando periodicamente os eventos indeterminados para ajustar a regra.</p>
</section>

<section class="secao">
<h1>7 CONSIDERAÇÕES FINAIS</h1>
<p>Este relatório propôs um pipeline de pré-processamento para um sensor de vibração industrial, organizado a partir da
pipeline de sete etapas do material da unidade, e o demonstrou sobre dados simulados com gabarito. As respostas às
questões da atividade são:</p>
<ol class="alinea">
<li><b>dados faltantes</b>: torná-los explícitos numa grade regular e diagnosticar o mecanismo (MCAR, MAR ou MNAR). Mesmo
com 2% de ausência aleatória, a média não é adequada, porque mistura regimes e apaga a dinâmica. A interpolação linear,
que teve o menor erro medido, é usada em lacunas curtas; lacunas médias são interpoladas com marca de baixa confiança;
lacunas longas, que cruzam regimes ou com suspeita de MNAR, não são imputadas;</li>
<li><b>outliers</b>: regras de domínio para os valores fisicamente impossíveis e filtro de Hampel (mediana ± 4·MAD em
janela móvel) dentro de cada regime. Esse filtro combina as abordagens estatística e temporal e não sofre o mascaramento
do <i>z-score</i> global;</li>
<li><b>filtragem</b>: Hampel (não linear) para os impulsos e passa-baixa Butterworth de fase zero para o ruído de alta
frequência, com versão causal (Butterworth ou suavização exponencial) no tempo real. Eventos curtos são detectados sobre
o sinal não filtrado;</li>
<li><b>falha real ou ruído</b>: distinguir outlier natural de outlier por erro por persistência, corroboração por sensor
redundante ou grandeza acoplada, plausibilidade física e contexto operacional. Na dúvida, o pico é preservado e marcado,
nunca apagado;</li>
<li><b>normalização</b>: não para alarmes e relatórios, que ficam em mm/s comparáveis à ISO 10816, nem para modelos
baseados em árvores. Sim, de forma robusta e por regime, para modelos sensíveis à escala, com parâmetros ajustados só
no período de treino, divisão cronológica e sem operações que usem o futuro;</li>
<li><b>auditoria</b>: bruto imutável com <i>hash</i>, marcação por amostra sem sobrescrita, parâmetros e versão do código,
contagens por etapa e decisão justificada sobre cada evento.</li>
</ol>
<p>No contexto do Sentinela Pomba, a mesma estrutura pode substituir o saneamento atual (regra R8) da instrumentação de
vibração das comportas, que hoje marca leituras nulas, fora de faixa e saltos, mas não as classifica. A principal
melhoria seria usar o piezômetro e a célula de carga como grandezas de corroboração antes de disparar a regra R5 de risco
estrutural.</p>
</section>
'''

REFERENCIAS = [
    'AGGARWAL, C. C. (ed.). <b>Managing and mining sensor data</b>. New York: Springer, 2013.',
    'HAMPEL, F. R. The influence curve and its role in robust estimation. <b>Journal of the American Statistical Association</b>, [<i>s. l.</i>], v. 69, n. 346, p. 383-393, 1974.',
    'HAN, J.; KAMBER, M.; PEI, J. <b>Data mining</b>: concepts and techniques. 3. ed. Waltham: Morgan Kaufmann, 2012.',
    'IGLEWICZ, B.; HOAGLIN, D. C. <b>How to detect and handle outliers</b>. Milwaukee: ASQC Quality Press, 1993. (The ASQC Basic References in Quality Control: Statistical Techniques, v. 16).',
    'INTERNATIONAL ORGANIZATION FOR STANDARDIZATION. <b>ISO 10816-1</b>: mechanical vibration: evaluation of machine vibration by measurements on non-rotating parts: part 1: general guidelines. Geneva: ISO, 1995.',
    'KALMAN, R. E. A new approach to linear filtering and prediction problems. <b>Journal of Basic Engineering</b>, [<i>s. l.</i>], v. 82, n. 1, p. 35-45, 1960.',
    'LITTLE, R. J. A.; RUBIN, D. B. <b>Statistical analysis with missing data</b>. 3. ed. Hoboken: Wiley, 2019.',
    'OPPENHEIM, A. V.; SCHAFER, R. W. <b>Discrete-time signal processing</b>. 3. ed. Upper Saddle River: Pearson, 2010.',
    'PEARSON, R. K. Outliers in process modeling and identification. <b>IEEE Transactions on Control Systems Technology</b>, [<i>s. l.</i>], v. 10, n. 1, p. 55-63, 2002.',
    'RANDALL, R. B. <b>Vibration-based condition monitoring</b>: industrial, aerospace and automotive applications. Chichester: Wiley, 2011.',
    'SAVITZKY, A.; GOLAY, M. J. E. Smoothing and differentiation of data by simplified least squares procedures. <b>Analytical Chemistry</b>, [<i>s. l.</i>], v. 36, n. 8, p. 1627-1639, 1964.',
    'TUKEY, J. W. <b>Exploratory data analysis</b>. Reading: Addison-Wesley, 1977.',
    'UNIVERSIDADE FEDERAL DE JUIZ DE FORA. Departamento de Ciência da Computação. <b>Pré-processamento de dados de sensores</b>: unidade 3, semana 3. Juiz de Fora: UFJF, [2025]. Material didático da disciplina Análise de Dados de Dispositivos IoT e de Sensores (1322010).',
    'VIRTANEN, P. <i>et al.</i> SciPy 1.0: fundamental algorithms for scientific computing in Python. <b>Nature Methods</b>, [<i>s. l.</i>], v. 17, p. 261-272, 2020.',
]


def numerar(html):
    for pref, itens in (('fig', FIGURAS), ('qua', QUADROS), ('tab', TABELAS)):
        for i, it in enumerate(itens, 1):
            html = html.replace('{{%s:%s}}' % (pref, it[0]), str(i)).replace('{{%st:%s}}' % (pref, it[0]), it[1])
            if pref == 'fig':
                html = html.replace('{{figf:%s}}' % it[0], it[2])
    resto = re.findall(r'\{\{[a-z]+:[a-z_]+\}\}', html)
    if resto:
        raise SystemExit(f'Marcadores não resolvidos: {sorted(set(resto))}')
    return html


def linha(rot, chave, classe=''):
    return f'<li class="{classe}"><span class="rot">{rot}</span><span class="pont"></span><span class="pg">[[pg:{chave}]]</span></li>'


def chaves_listas():
    return ([f'Figura {i} – {t}' for i, (_, t, _f) in enumerate(FIGURAS, 1)]
            + [f'Quadro {i} – {t}' for i, (_, t) in enumerate(QUADROS, 1)]
            + [f'Tabela {i} – {t}' for i, (_, t) in enumerate(TABELAS, 1)])


def montar(paginas=None):
    lf = ''.join(linha(f'Figura {i} – {t}', f'Figura {i} – {t}') for i, (_, t, _f) in enumerate(FIGURAS, 1))
    lq = ''.join(linha(f'Quadro {i} – {t}', f'Quadro {i} – {t}') for i, (_, t) in enumerate(QUADROS, 1))
    lt = ''.join(linha(f'Tabela {i} – {t}', f'Tabela {i} – {t}') for i, (_, t) in enumerate(TABELAS, 1))
    sumario = ''.join(linha(t, t, f'n{n}') for n, t in SUMARIO)
    refs = ''.join(f'<p>{r}</p>' for r in REFERENCIAS)
    corpo = (CAPA + RESUMO
             + f'<section class="pre"><h1 class="sem-numero">LISTA DE FIGURAS</h1><ul class="lista ilus">{lf}</ul>'
             + f'<h1 class="sem-numero" style="margin-top:24pt">LISTA DE QUADROS</h1><ul class="lista ilus">{lq}</ul>'
             + f'<h1 class="sem-numero" style="margin-top:24pt">LISTA DE TABELAS</h1><ul class="lista ilus">{lt}</ul></section>'
             + f'<section class="pre"><h1 class="sem-numero">SUMÁRIO</h1><ul class="lista">{sumario}</ul></section>'
             + CORPO + f'<section class="secao refs"><h1 class="sem-numero">REFERÊNCIAS</h1>{refs}</section>')
    html = numerar(corpo)

    def sub(m):
        if paginas is None:
            return '00'
        return str(paginas[m.group(1)])
    html = re.sub(r'\[\[pg:(.*?)\]\]', sub, html)
    extra = 'figure.ilus .ilus-corpo img { border: none; } pre.codigo { font-size: 8pt; }'
    return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>{TITULO}: {SUBTITULO}</title>'
            f'<style>{CSS}{extra}</style></head><body>{html}</body></html>')


def render(html, destino):
    caminho = os.path.join(AQUI, '_relatorio.html')
    with open(caminho, 'w', encoding='utf-8') as f:
        f.write(html)
    subprocess.run(['node', RENDER, caminho, destino], check=True)


def main():
    tmp1, tmp2 = os.path.join(AQUI, '_p1.pdf'), os.path.join(AQUI, '_p2.pdf')
    render(montar(None), tmp1)
    mapa, _ = mapa_paginas(tmp1)
    chaves = [t for _, t in SUMARIO] + chaves_listas()
    falta = [c for c in chaves if c not in mapa]
    if falta:
        raise SystemExit(f'Títulos ausentes no PDF: {falta}\nDisponíveis: {list(mapa)[:80]}')
    paginas = {c: mapa[c] for c in chaves}
    render(montar(paginas), tmp2)
    mapa2, total = mapa_paginas(tmp2)
    div = [c for c in chaves if mapa2.get(c) != paginas[c]]
    if div:
        raise SystemExit(f'Paginação mudou entre as passagens: {div}')
    inicio = mapa2['1 INTRODUÇÃO']
    pdfmetrics.registerFont(TTFont('LibSerif', '/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf'))
    leitor, escritor = PdfReader(tmp2), PdfWriter()
    for i, pagina in enumerate(leitor.pages):
        if i >= inicio:
            buf = io.BytesIO()
            w, h = float(pagina.mediabox.width), float(pagina.mediabox.height)
            c = canvas.Canvas(buf, pagesize=(w, h))
            c.setFont('LibSerif', 10)
            c.drawRightString(w - 20 * mm, h - 20 * mm - 7, str(i))
            c.save()
            buf.seek(0)
            pagina.merge_page(PdfReader(buf).pages[0])
        escritor.add_page(pagina)
    escritor.add_metadata({'/Title': f'{TITULO}: {SUBTITULO}', '/Author': AUTOR, '/Creator': AUTOR, '/Producer': AUTOR,
                           '/Subject': 'Atividade da Unidade 3 – Análise de Dados de Dispositivos IoT e de Sensores (UFJF)',
                           '/Keywords': 'internet das coisas; pré-processamento; vibração; outliers; dados faltantes; auditoria'})
    for t in [t for _, t in SUMARIO]:
        escritor.add_outline_item(t, mapa2[t])
    with open(SAIDA, 'wb') as f:
        escritor.write(f)
    for arq in (tmp1, tmp2, os.path.join(AQUI, '_relatorio.html')):
        os.remove(arq)
    print(f'OK: {os.path.normpath(SAIDA)} ({total} páginas; texto a partir da página {inicio})')


if __name__ == '__main__':
    main()
