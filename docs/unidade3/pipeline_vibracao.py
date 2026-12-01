# -*- coding: utf-8 -*-
"""Atividade da Unidade 3 – Pipeline de pré-processamento de um sensor de vibração industrial.

Gera um dia de dados simulados (1 Hz) com as características do enunciado, aplica o pipeline
proposto no relatório e grava figuras, métricas e a trilha de auditoria.

Uso:  python3 pipeline_vibracao.py            (numpy, pandas, scipy, matplotlib)
Saída: saida/  (figuras PNG, auditoria.json, amostra_tratada.csv)
"""
import hashlib
import json
import os
import platform
import subprocess
from datetime import datetime, timezone

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import scipy  # noqa: E402
from scipy import signal  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, 'saida')
SEMENTE = 1322010

# Parâmetros do pipeline: versionados e gravados na trilha de auditoria.
P = {
    'fs_hz': 1.0,
    'fundo_escala_mm_s': 50.0,          # faixa do transmissor (saturação)
    'faixa_fisica_mm_s': [0.0, 50.0],
    'corrente_regimes_a': {'parada': 2.0, 'parcial': 45.0},  # < 2 A parada; < 45 A parcial; ≥ 45 A plena
    'transicao_s': 120,                  # janela após mudança de regime tratada como partida/transição
    'hampel_janela_s': 61,
    'hampel_k': 4.0,
    'evento_persistencia_s': 5,          # pico real precisa persistir ≥ 5 s
    'evento_corrob_ratio': 0.5,          # sensor redundante deve subir ≥ 50% do excesso do principal
    'lacuna_curta_s': 5,                 # interpolação linear
    'lacuna_media_s': 60,                # interpolação linear com confiança reduzida
    'filtro': {'tipo': 'butterworth', 'ordem': 4, 'corte_hz': 0.05, 'fase_zero': True},
    'janela_features_s': 60,
    'iso10816_zonas_mm_s': {'A/B': 2.8, 'B/C': 7.1, 'C/D': 11.2},  # classe II (máquina média, base rígida)
}

REGIME_NOME = {0: 'parada', 1: 'partida/transição', 2: 'carga parcial', 3: 'carga plena'}
REGIME_COR = {0: '#bdbdbd', 1: '#f2c14e', 2: '#7fb3d5', 3: '#1f4e79'}


# --------------------------------------------------------------------------- 0. dados simulados
def simular(rng):
    n = 24 * 3600
    t = pd.date_range('2026-11-16T00:00:00Z', periods=n, freq='1s')
    s = np.arange(n)

    # Agenda de operação (hora início, hora fim, regime “verdadeiro”)
    agenda = [(0, 6, 'parada'), (6, 10, 'plena'), (10, 12, 'parcial'), (12, 13, 'parada'),
              (13, 18, 'plena'), (18, 22, 'parcial'), (22, 24, 'parada')]
    base = np.zeros(n); corrente = np.zeros(n)
    for h0, h1, r in agenda:
        sl = slice(h0 * 3600, h1 * 3600)
        base[sl] = {'parada': 0.25, 'parcial': 2.2, 'plena': 3.6}[r]
        corrente[sl] = {'parada': 0.3, 'parcial': 32.0, 'plena': 58.0}[r]
    # Transitório de partida: sobrevibração que decai em ~60 s (passagem por ressonância)
    for h0, _, r in agenda:
        if r != 'parada' and h0 > 0:
            i0 = h0 * 3600
            k = np.arange(240)
            base[i0:i0 + 240] += 3.0 * np.exp(-k / 40.0)
            corrente[i0:i0 + 240] += 120 * np.exp(-k / 8.0)   # corrente de partida
    # Variação lenta (carga do processo)
    base *= 1 + 0.05 * np.sin(2 * np.pi * s / 5400)

    # Falha real 1: degradação de mancal 15:30–16:10 (sobe até ~8,5 mm/s e é corrigida)
    i0, i1 = int(15.5 * 3600), int(16 + 10 / 60) * 3600 + 600
    rampa = np.clip((s[i0:i1] - i0) / 1200, 0, 1)
    base[i0:i1] += 5.0 * rampa
    # Falha real 2: impacto/batida de 20 s às 08:47 (curta, mas persistente e corroborada)
    j0 = 8 * 3600 + 47 * 60
    base[j0:j0 + 20] += 14.0 * np.hanning(20) + 6.0

    # Temperatura do mancal: segue a vibração com inércia (constante ~15 min)
    temp = 30 + signal.lfilter([1 / 900], [1, -(1 - 1 / 900)], (base - 0.25) * 4.0, zi=[0])[0]

    ruido_hf = rng.normal(0, 0.35, n) * (base > 0.5) + rng.normal(0, 0.05, n)
    principal = np.abs(base + ruido_hf)
    redundante = np.abs(base * 0.92 + rng.normal(0, 0.35, n) * (base > 0.5) + rng.normal(0, 0.05, n))

    verdade = np.zeros(n, dtype='<U12')
    verdade[:] = ''
    verdade[i0 + 300:i1] = 'falha_real'
    verdade[j0:j0 + 20] = 'falha_real'

    # Picos espúrios (EMI, cabo, glitch de ADC): 1–2 amostras, valores enormes, só no principal
    idx_pico = rng.choice(np.arange(600, n - 600), 45, replace=False)
    for i in idx_pico:
        largura = rng.integers(1, 3)
        principal[i:i + largura] = rng.uniform(25, 140, largura)
        verdade[i:i + largura] = 'artefato'
    principal = np.minimum(principal, 999.9)  # valores acima do fundo de escala chegam “estourados”

    # ~2% de ausentes: 1,4% isolados + algumas rajadas (perda de pacotes)
    falt = np.zeros(n, dtype=bool)
    falt[rng.choice(n, int(0.014 * n), replace=False)] = True
    for ini, dur in [(3 * 3600 + 100, 30), (9 * 3600 + 1200, 45), (14 * 3600 + 600, 180), (19 * 3600 + 50, 12),
                     (20 * 3600 + 777, 240)]:
        falt[ini:ini + dur] = True
    principal[falt] = np.nan

    df = pd.DataFrame({'ts': t, 'vib_mm_s': np.round(principal, 3), 'vib_red_mm_s': np.round(redundante, 3),
                       'corrente_a': np.round(corrente + rng.normal(0, 0.4, n), 2), 'temp_mancal_c': np.round(temp, 2),
                       '_verdade': verdade})
    # Simula entrega real: 30 linhas duplicadas (retransmissão) e 20 fora de ordem
    dup = df.sample(30, random_state=SEMENTE)
    df = pd.concat([df, dup]).sample(frac=1, random_state=SEMENTE).sort_values('ts', kind='stable')
    trocas = rng.choice(len(df) - 1, 20, replace=False)
    arr = df.to_numpy()
    for i in trocas:
        arr[[i, i + 1]] = arr[[i + 1, i]]
    return pd.DataFrame(arr, columns=df.columns).astype({'vib_mm_s': float, 'vib_red_mm_s': float,
                                                        'corrente_a': float, 'temp_mancal_c': float})


def sha256_df(df):
    return hashlib.sha256(pd.util.hash_pandas_object(df, index=False).values.tobytes()).hexdigest()


# --------------------------------------------------------------------------- pipeline
def pipeline(bruto):
    log = []

    def etapa(nome, **kw):
        log.append({'etapa': nome, **kw})

    # 1. Ingestão: preservação do bruto
    etapa('1_ingestao', linhas=len(bruto), sha256_bruto=sha256_df(bruto.drop(columns='_verdade')))

    # 2. Validação estrutural: ordenação, duplicados, grade regular de 1 Hz
    df = bruto.copy()
    df['ts'] = pd.to_datetime(df['ts'], utc=True)
    fora_ordem = int((df['ts'].diff().dt.total_seconds() < 0).sum())
    df = df.sort_values('ts', kind='stable')
    n_dup = int(df.duplicated('ts').sum())
    df = df.drop_duplicates('ts', keep='first').set_index('ts')
    grade = pd.date_range(df.index.min(), df.index.max(), freq='1s')
    sem_linha = int(len(grade) - len(df))
    df = df.reindex(grade)
    df.index.name = 'ts'
    df['vib_bruto'] = df['vib_mm_s']
    df['flag'] = ''
    etapa('2_validacao_estrutural', fora_de_ordem=fora_ordem, duplicados_removidos=n_dup,
          timestamps_ausentes_na_grade=sem_linha, amostras_na_grade=len(df))

    # 3. Faixa física e saturação
    lo, hi = P['faixa_fisica_mm_s']
    nulo = df['vib_mm_s'].isna()
    fora = (~nulo) & ((df['vib_mm_s'] < lo) | (df['vib_mm_s'] > hi))
    df.loc[nulo, 'flag'] = 'ausente'
    df.loc[fora, 'flag'] = 'fora_faixa'
    etapa('3_faixa_fisica', ausentes=int(nulo.sum()), pct_ausentes=round(100 * nulo.mean(), 2),
          fora_de_faixa=int(fora.sum()))

    # 4. Segmentação por regime (corrente do motor como variável de contexto)
    c = df['corrente_a'].interpolate(limit=5)
    reg = np.where(c < P['corrente_regimes_a']['parada'], 0, np.where(c < P['corrente_regimes_a']['parcial'], 2, 3))
    reg = pd.Series(reg, index=df.index)
    # Corrente de partida ultrapassa o limiar de “plena”: suaviza com mediana de 31 s antes de rotular
    reg = reg.rolling(31, center=True, min_periods=1).median().round().astype(int)
    mud = reg.ne(reg.shift()).to_numpy().copy()
    mud[0] = False
    trans = np.zeros(len(df), dtype=bool)
    for i in np.flatnonzero(mud):
        if reg.iloc[i] != 0:
            trans[i:i + P['transicao_s']] = True
    reg = reg.copy(); reg.iloc[trans] = 1
    df['regime'] = reg
    df['segmento'] = (df['regime'] != df['regime'].shift()).cumsum()
    etapa('4_segmentacao_regime', segmentos=int(df['segmento'].nunique()),
          segundos_por_regime={REGIME_NOME[k]: int(v) for k, v in df['regime'].value_counts().sort_index().items()})

    # 5. Detecção de outliers: Hampel (mediana ± k·1,4826·MAD), calculado DENTRO de cada segmento
    v = df['vib_mm_s'].where(df['flag'] == '')
    w = P['hampel_janela_s']
    med = v.groupby(df['segmento']).transform(lambda x: x.rolling(w, center=True, min_periods=5).median())
    mad = (v - med).abs().groupby(df['segmento']).transform(lambda x: x.rolling(w, center=True, min_periods=5).median())
    sigma = 1.4826 * mad.clip(lower=0.05)
    # Unilateral: interessa excesso de vibração (picos). Quedas pontuais são ruído e ficam no sinal.
    cand = ((v - med) > P['hampel_k'] * sigma) | (df['flag'] == 'fora_faixa')
    df['mediana_local'] = med
    df['candidato'] = cand
    etapa('5_outliers_hampel', candidatos=int(cand.sum()), janela_s=w, k=P['hampel_k'])

    # 6. Pico é falha real ou artefato? Agrupa candidatos contíguos (tolerância 2 s) e aplica 4 testes
    pos = np.flatnonzero(cand.to_numpy())
    rot = np.cumsum(np.r_[1, np.diff(pos) > 3])          # candidatos a ≤ 2 s de distância formam um grupo
    grupos = pd.Series(0, index=df.index)
    grupos.iloc[pos] = rot
    eventos = []
    excesso = (df['vib_mm_s'] - med)
    excesso_red = (df['vib_red_mm_s'] - df['vib_red_mm_s'].rolling(w, center=True, min_periods=5).median())
    for g, bloco in df[cand].groupby(grupos[cand]):
        ini, fim = bloco.index[0], bloco.index[-1]
        bloco = df.loc[ini:fim]
        dur = int((fim - ini).total_seconds()) + 1
        ex = float(np.nanmax(excesso.loc[ini:fim])) if excesso.loc[ini:fim].notna().any() else np.inf
        ex_red = float(np.nanmax(excesso_red.loc[ini:fim]))
        dt_temp = float(df['temp_mancal_c'].loc[fim:fim + pd.Timedelta(minutes=10)].max()
                        - df['temp_mancal_c'].loc[ini - pd.Timedelta(minutes=2):ini].mean())
        testes = {
            'persistencia': dur >= P['evento_persistencia_s'],
            'corroboracao_redundante': ex_red >= P['evento_corrob_ratio'] * min(ex, 50),
            'plausibilidade_fisica': bool(np.nanmax(bloco['vib_bruto'].fillna(0)) <= P['fundo_escala_mm_s']),
            'fora_de_transicao': bool((bloco['regime'] != 1).all()),
        }
        if testes['persistencia'] and testes['corroboracao_redundante'] and testes['plausibilidade_fisica']:
            classe = 'falha_real'
        elif not testes['corroboracao_redundante'] and dur <= 2:
            classe = 'artefato'
        else:
            classe = 'indeterminado'
        eventos.append({'inicio': ini.isoformat(), 'fim': fim.isoformat(), 'duracao_s': dur,
                        'pico_mm_s': None if np.isnan(np.nanmax(bloco['vib_bruto'])) else float(np.nanmax(bloco['vib_bruto'])),
                        'excesso_principal': None if np.isinf(ex) else round(ex, 2), 'excesso_redundante': round(ex_red, 2),
                        'delta_temp_c': round(dt_temp, 2), 'testes': testes, 'classe': classe,
                        'regime': REGIME_NOME[int(bloco['regime'].mode()[0])]})
        alvo = df.loc[ini:fim].index[cand.loc[ini:fim] | (classe != 'artefato')]
        df.loc[alvo, 'flag'] = np.where(df.loc[alvo, 'flag'] == 'ausente', 'ausente', 'pico_' + classe)
    contagem = pd.Series([e['classe'] for e in eventos]).value_counts().to_dict()
    etapa('6_classificacao_picos', grupos=len(eventos), por_classe=contagem)

    # Avaliação contra o gabarito da simulação (só possível porque os dados são simulados)
    verd = df['_verdade'].fillna('')
    art_verd = (verd == 'artefato') & df['vib_bruto'].notna()
    art_det = df['flag'] == 'pico_artefato'
    real_verd = verd == 'falha_real'
    real_det = df['flag'] == 'pico_falha_real'
    etapa('6b_validacao_gabarito',
          artefatos_verdadeiros=int(art_verd.sum()), artefatos_detectados_corretamente=int((art_verd & art_det).sum()),
          amostras_falha_real_marcadas_artefato=int((real_verd & art_det).sum()),
          amostras_ruido_normal_marcadas_artefato=int((art_det & (verd == '')).sum()),
          eventos_falha_real_detectados=int(len({e['inicio'][:13] for e in eventos if e['classe'] == 'falha_real'})))

    # 7. Remoção de artefatos (vira lacuna) – eventos reais e indeterminados PERMANECEM
    df['vib_limpo'] = df['vib_mm_s'].where(~df['flag'].isin(['pico_artefato', 'fora_faixa']))
    etapa('7_remocao_artefatos', amostras_anuladas=int(df['flag'].isin(['pico_artefato', 'fora_faixa']).sum()))

    # 8. Dados faltantes: por tamanho de lacuna, sem atravessar mudança de regime
    na = df['vib_limpo'].isna()
    bloco_na = (na != na.shift()).cumsum()
    tam = na.groupby(bloco_na).transform('sum').where(na, 0)
    # lacuna atravessa fronteira de segmento?
    seg_ant = df['segmento'].where(~na).ffill()
    seg_dep = df['segmento'].where(~na).bfill()
    cruza = (seg_ant != seg_dep) & na
    interp = df['vib_limpo'].interpolate(method='time', limit_area='inside')
    curta = na & (tam <= P['lacuna_curta_s']) & ~cruza
    media = na & (tam > P['lacuna_curta_s']) & (tam <= P['lacuna_media_s']) & ~cruza
    df['vib_imputado'] = df['vib_limpo']
    df.loc[curta | media, 'vib_imputado'] = interp[curta | media]
    df['imputacao'] = ''
    df.loc[curta, 'imputacao'] = 'linear_curta'
    df.loc[media, 'imputacao'] = 'linear_media_baixa_confianca'
    df.loc[na & ~(curta | media), 'imputacao'] = 'nao_imputado'
    # O padrão de ausência é aleatório? Compara taxa de ausentes por regime
    taxa_reg = df.groupby('regime')['vib_bruto'].apply(lambda x: round(100 * x.isna().mean(), 2))
    etapa('8_faltantes', lacunas_curtas_amostras=int(curta.sum()), lacunas_medias_amostras=int(media.sum()),
          nao_imputadas_amostras=int((na & ~(curta | media)).sum()),
          pct_ausente_por_regime={REGIME_NOME[k]: v for k, v in taxa_reg.items()})

    # 9. Filtragem: Butterworth passa-baixa, fase zero (filtfilt), por trecho contínuo
    b, a = signal.butter(P['filtro']['ordem'], P['filtro']['corte_hz'], fs=P['fs_hz'])
    df['vib_filtrado'] = np.nan
    cont = df['vib_imputado'].notna()
    trecho = (cont != cont.shift()).cumsum()
    for _, idx in df[cont].groupby(trecho[cont]).groups.items():
        x = df.loc[idx, 'vib_imputado'].to_numpy()
        if len(x) > 3 * max(len(a), len(b)):
            df.loc[idx, 'vib_filtrado'] = signal.filtfilt(b, a, x)
        else:
            df.loc[idx, 'vib_filtrado'] = x
    ruido_antes = float((df['vib_imputado'] - df['vib_filtrado']).std())
    etapa('9_filtragem', **P['filtro'], desvio_ruido_removido_mm_s=round(ruido_antes, 3))

    # 10. Features por janela de 60 s (sobre o sinal limpo NÃO filtrado – preserva impulsos reais)
    j = f"{P['janela_features_s']}s"
    feat = pd.DataFrame({
        'rms_mm_s': df['vib_imputado'].pow(2).resample(j).mean().pow(0.5),
        'pico_mm_s': df['vib_imputado'].resample(j).max(),
        'curtose': df['vib_imputado'].resample(j).apply(lambda x: x.dropna().kurt() if x.notna().sum() > 10 else np.nan),
        'temp_mancal_c': df['temp_mancal_c'].resample(j).mean(),
        'corrente_a': df['corrente_a'].resample(j).mean(),
        'regime': df['regime'].resample(j).agg(lambda x: x.mode()[0]),
        'cobertura_pct': df['vib_bruto'].notna().resample(j).mean() * 100,
    })
    feat['fator_crista'] = feat['pico_mm_s'] / feat['rms_mm_s']
    z = P['iso10816_zonas_mm_s']
    feat['zona_iso'] = pd.cut(feat['rms_mm_s'], [-1, z['A/B'], z['B/C'], z['C/D'], 1e9], labels=['A', 'B', 'C', 'D'])

    # 11. Padronização robusta POR REGIME, parâmetros ajustados só no período de referência (manhã, máquina sã)
    ref = feat.loc[:'2026-11-16T08:30:00Z']
    stats = {}
    feat['rms_z_regime'] = np.nan
    for r in (2, 3):
        rr = ref[ref['regime'] == r]['rms_mm_s'].dropna()
        if len(rr) < 10:
            rr = feat[(feat['regime'] == r)].loc[:'2026-11-16T12:00:00Z']['rms_mm_s'].dropna()
        mediana, iqr = float(rr.median()), float(rr.quantile(.75) - rr.quantile(.25))
        stats[REGIME_NOME[r]] = {'mediana': round(mediana, 4), 'iqr': round(iqr, 4), 'n_janelas': int(len(rr))}
        m = feat['regime'] == r
        feat.loc[m, 'rms_z_regime'] = (feat.loc[m, 'rms_mm_s'] - mediana) / iqr
    # Degradação lenta não é “pico”: é detectada no nível das features (z ≥ 3 em ≥ 3 janelas seguidas)
    alto = (feat['rms_z_regime'] >= 3).astype(int)
    seq = alto.groupby((alto != alto.shift()).cumsum()).transform('sum') * alto
    tend = feat[seq >= 3]
    if len(tend):
        g = (tend.index.to_series().diff() != pd.Timedelta(j)).cumsum()
        for _, b2 in tend.groupby(g):
            eventos.append({'inicio': b2.index[0].isoformat(), 'fim': (b2.index[-1] + pd.Timedelta(j)).isoformat(),
                            'duracao_s': int(len(b2) * P['janela_features_s']), 'pico_mm_s': round(float(b2['pico_mm_s'].max()), 3),
                            'rms_max_mm_s': round(float(b2['rms_mm_s'].max()), 3), 'z_max': round(float(b2['rms_z_regime'].max()), 1),
                            'zona_iso_max': str(b2['zona_iso'].max()),
                            'delta_temp_c': round(float(b2['temp_mancal_c'].max() - feat['temp_mancal_c'].loc[:b2.index[0]].iloc[-15:].mean()), 2),
                            'testes': {'z_robusto>=3_por_3_janelas': True}, 'classe': 'tendencia_degradacao',
                            'regime': REGIME_NOME[int(b2['regime'].mode()[0])]})
    etapa('10b_alarme_tendencia', eventos=int(sum(e['classe'] == 'tendencia_degradacao' for e in eventos)))
    etapa('10_11_features_padronizacao', janelas=len(feat), escala='robusta (mediana/IQR) por regime',
          parametros=stats, zonas_iso={k: int(v) for k, v in feat['zona_iso'].value_counts().sort_index().items()})

    return df, feat, eventos, log


# --------------------------------------------------------------------------- figuras
def sombrear_regimes(ax, df):
    r = df['regime']
    seg = (r != r.shift()).cumsum()
    for _, s in r.groupby(seg):
        ax.axvspan(s.index[0], s.index[-1], color=REGIME_COR[int(s.iloc[0])], alpha=0.18, lw=0)


def figuras(df, feat, eventos):
    plt.rcParams.update({'font.family': 'Liberation Sans', 'font.size': 9, 'axes.spines.top': False,
                         'axes.spines.right': False, 'figure.dpi': 150})
    hh = matplotlib.dates.DateFormatter('%H:%M', tz='UTC')

    # F1 – dia completo: bruto x tratado, com regimes
    fig, ax = plt.subplots(2, 1, figsize=(7.2, 4.6), sharex=True)
    sombrear_regimes(ax[0], df)
    ax[0].plot(df.index, df['vib_bruto'], lw=0.3, color='#555')
    ax[0].set_ylabel('mm/s (bruto)')
    ax[0].set_yscale('symlog', linthresh=10)
    ax[0].set_title('Sinal bruto: picos espúrios de até ~140 mm/s (escala log acima de 10 mm/s)', fontsize=9, loc='left')
    sombrear_regimes(ax[1], df)
    ax[1].plot(df.index, df['vib_filtrado'], lw=0.7, color='#1f4e79')
    for nome, lim in P['iso10816_zonas_mm_s'].items():
        ax[1].axhline(lim, ls='--', lw=0.6, color='#b03a2e')
        ax[1].text(df.index[200], lim + 0.15, f'ISO 10816 {nome}', fontsize=7, color='#b03a2e')
    ax[1].set_ylabel('mm/s (tratado)')
    ax[1].set_title('Após o pipeline: artefatos removidos, lacunas tratadas, filtro passa-baixa', fontsize=9, loc='left')
    ax[1].xaxis.set_major_formatter(hh)
    hand = [plt.Rectangle((0, 0), 1, 1, color=REGIME_COR[k], alpha=0.4) for k in REGIME_NOME]
    fig.legend(hand, REGIME_NOME.values(), ncol=4, loc='lower center', frameon=False, fontsize=8)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(os.path.join(SAIDA, 'f1_dia_bruto_tratado.png')); plt.close(fig)

    # F2 – zoom em um artefato x falha real (impacto)
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.8))
    art = next(e for e in eventos if e['classe'] == 'artefato' and e['regime'] == 'carga plena')
    real = next(e for e in eventos if e['classe'] == 'falha_real' and e['duracao_s'] < 60)
    for a_, e, tit in ((ax[0], art, 'Artefato: 1–2 amostras, sem eco no redundante'),
                       (ax[1], real, 'Falha real: persiste e é corroborada')):
        c = pd.Timestamp(e['inicio'])
        sl = slice(c - pd.Timedelta(seconds=60), c + pd.Timedelta(seconds=80))
        a_.plot(df.loc[sl].index, df.loc[sl, 'vib_bruto'], marker='.', ms=2.5, lw=0.7, color='#555', label='principal (bruto)')
        a_.plot(df.loc[sl].index, df.loc[sl, 'vib_red_mm_s'], lw=0.8, color='#e67e22', label='redundante')
        a_.plot(df.loc[sl].index, df.loc[sl, 'mediana_local'], lw=0.8, ls='--', color='#1f4e79', label='mediana móvel (Hampel)')
        a_.set_title(tit, fontsize=9, loc='left')
        a_.xaxis.set_major_formatter(matplotlib.dates.DateFormatter('%H:%M:%S', tz='UTC'))
        a_.tick_params(axis='x', labelsize=7)
        a_.set_ylabel('mm/s')
    ax[0].legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(SAIDA, 'f2_artefato_vs_falha.png')); plt.close(fig)

    # F3 – tratamento de lacunas
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.6))
    for a_, c, tit in ((ax[0], '2026-11-16T09:20:00Z', 'Lacuna de 45 s: interpolada, baixa confiança'),
                       (ax[1], '2026-11-16T20:12:57Z', 'Lacuna de 240 s: NÃO imputada')):
        c = pd.Timestamp(c)
        sl = slice(c - pd.Timedelta(seconds=120), c + pd.Timedelta(seconds=360 if '240' in tit else 170))
        d = df.loc[sl]
        a_.plot(d.index, d['vib_bruto'], lw=0.7, color='#555', label='bruto')
        imp = d['vib_imputado'].where(d['imputacao'] != '')
        a_.plot(d.index, imp, lw=1.4, color='#c0392b', label='imputado')
        a_.plot(d.index, d['vib_filtrado'], lw=0.9, color='#1f4e79', label='filtrado')
        a_.set_title(tit, fontsize=9, loc='left'); a_.set_ylabel('mm/s')
        a_.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(5))
        a_.xaxis.set_major_formatter(hh)
    ax[0].legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(SAIDA, 'f3_lacunas.png')); plt.close(fig)

    # F4 – espectro antes/depois do filtro (Welch) em trecho de carga plena
    sl = slice('2026-11-16T13:10:00Z', '2026-11-16T15:00:00Z')
    x0 = df.loc[sl, 'vib_imputado'].interpolate().bfill().to_numpy()
    x1 = df.loc[sl, 'vib_filtrado'].interpolate().bfill().to_numpy()
    f, p0 = signal.welch(x0 - x0.mean(), fs=1, nperseg=1024)
    _, p1 = signal.welch(x1 - x1.mean(), fs=1, nperseg=1024)
    fig, ax = plt.subplots(figsize=(7.2, 2.5))
    ax.semilogy(f, p0, lw=0.8, color='#555', label='antes do filtro')
    ax.semilogy(f, p1, lw=0.9, color='#1f4e79', label='após Butterworth 4ª ordem, fc = 0,05 Hz, filtfilt')
    ax.axvline(P['filtro']['corte_hz'], ls='--', color='#b03a2e', lw=0.7)
    ax.set_xlabel('frequência (Hz)'); ax.set_ylabel('DEP (mm²/s² / Hz)')
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(SAIDA, 'f4_espectro.png')); plt.close(fig)

    # F5 – padronização: RMS bruto x z robusto por regime
    fig, ax = plt.subplots(2, 1, figsize=(7.2, 3.8), sharex=True)
    for r in (2, 3):
        m = feat['regime'] == r
        ax[0].scatter(feat.index[m], feat['rms_mm_s'][m], s=3, color=REGIME_COR[r], label=REGIME_NOME[r])
        ax[1].scatter(feat.index[m], feat['rms_z_regime'][m], s=3, color=REGIME_COR[r])
    ax[0].axhline(7.1, ls='--', lw=0.6, color='#b03a2e'); ax[0].text(0.01, 7.3, 'ISO 10816 B/C (unidade física)', fontsize=7, color='#b03a2e', transform=ax[0].get_yaxis_transform())
    ax[0].set_ylabel('RMS 60 s (mm/s)'); ax[0].legend(fontsize=7, frameon=False, markerscale=3)
    ax[1].axhline(3, ls='--', lw=0.6, color='#b03a2e'); ax[1].text(0.01, 3.6, 'z robusto = 3', fontsize=7, color='#b03a2e', transform=ax[1].get_yaxis_transform())
    ax[1].set_ylabel('z robusto por regime'); ax[1].set_ylim(-5, 40)
    ax[1].xaxis.set_major_formatter(hh)
    fig.tight_layout()
    fig.savefig(os.path.join(SAIDA, 'f5_padronizacao.png')); plt.close(fig)


# --------------------------------------------------------------------------- comparação de imputação
METODOS_IMP = ['media_global', 'media_regime', 'mediana_global', 'locf', 'nocb', 'linear', 'spline_cubica',
               'polinomio_grau9']
TAMANHOS_LACUNA = [1, 5, 30, 120]


def _imputar(metodo, xl, yl, xr, yr, xg, ctx):
    """xl/yl: contexto à esquerda; xr/yr: contexto à direita; xg: posições da lacuna."""
    if metodo == 'media_global':
        return np.full(len(xg), ctx['media_global'])
    if metodo == 'media_regime':
        return np.full(len(xg), ctx['media_regime'])
    if metodo == 'mediana_global':
        return np.full(len(xg), ctx['mediana_global'])
    if metodo == 'locf':
        return np.full(len(xg), yl[-1])
    if metodo == 'nocb':
        return np.full(len(xg), yr[0])
    if metodo == 'linear':
        return np.interp(xg, [xl[-1], xr[0]], [yl[-1], yr[0]])
    x, y = np.r_[xl, xr], np.r_[yl, yr]
    if metodo == 'spline_cubica':
        from scipy.interpolate import CubicSpline
        return CubicSpline(x, y)(xg)
    if metodo == 'polinomio_grau9':
        c, esc = x.mean(), (x.max() - x.min()) / 2
        return np.polyval(np.polyfit((x - c) / esc, y, 9), (xg - c) / esc)
    raise ValueError(metodo)


def comparar_imputacao(df, rng, n=200, ctx_s=30):
    """Apaga trechos válidos conhecidos, imputa com cada método e compara com o valor que foi apagado."""
    v = df['vib_limpo'].to_numpy()
    reg = df['regime'].to_numpy()
    seg = df['segmento'].to_numpy()
    valido = ~np.isnan(v) & (df['flag'].to_numpy() == '') & np.isin(reg, [2, 3])
    mg, medg = float(np.nanmean(v)), float(np.nanmedian(v))
    media_reg = {r: float(np.nanmean(v[reg == r])) for r in (2, 3)}
    res = {m: {} for m in METODOS_IMP}
    for L in TAMANHOS_LACUNA:
        tot = L + 2 * ctx_s
        ok = np.convolve(valido.astype(int), np.ones(tot, int), 'valid') == tot
        ini = np.flatnonzero(ok)
        ini = ini[seg[ini] == seg[ini + tot - 1]]
        escolhidos = rng.choice(ini, n, replace=False)
        erros = {m: [] for m in METODOS_IMP}
        razao = {m: [] for m in METODOS_IMP}
        for i0 in escolhidos:
            xl = np.arange(i0, i0 + ctx_s); xg = np.arange(i0 + ctx_s, i0 + ctx_s + L); xr = np.arange(xg[-1] + 1, xg[-1] + 1 + ctx_s)
            verd = v[xg]
            ctx = {'media_global': mg, 'mediana_global': medg, 'media_regime': media_reg[int(reg[i0])]}
            for m in METODOS_IMP:
                est = _imputar(m, xl, v[xl], xr, v[xr], xg, ctx)
                erros[m].append(est - verd)
                if L >= 30:
                    razao[m].append(np.std(est) / np.std(verd))
        for m in METODOS_IMP:
            e = np.concatenate(erros[m])
            res[m][str(L)] = {'rmse': round(float(np.sqrt(np.mean(e ** 2))), 3),
                              'erro_max': round(float(np.max(np.abs(e))), 2),
                              'razao_desvio': round(float(np.mean(razao[m])), 2) if razao[m] else None}

    # Ordem das etapas: imputar ANTES de remover artefatos (lacuna de 5 s logo após um pico espúrio)
    bruto = df['vib_bruto'].to_numpy()
    flag = df['flag'].to_numpy()
    ordem = {'linear': {'antes': [], 'depois': []}, 'spline_cubica': {'antes': [], 'depois': []}}
    art = np.flatnonzero(flag == 'pico_artefato')
    fins = [i for i in art if i + 1 < len(flag) and flag[i + 1] != 'pico_artefato' and reg[i] in (2, 3)]
    for f in fins:
        xg = np.arange(f + 1, f + 6); xl = np.arange(f - ctx_s + 1, f + 1); xr = np.arange(f + 6, f + 6 + ctx_s)
        if np.isnan(v[xg]).any() or np.isnan(v[xr]).any() or seg[xl[0]] != seg[xr[-1]]:
            continue
        for m in ordem:
            yl_b = bruto[xl]
            if np.isnan(yl_b).any():
                continue
            ordem[m]['antes'].append(_imputar(m, xl, yl_b, xr, bruto[xr], xg, {}) - v[xg])
            ok = ~np.isnan(v[xl])
            ordem[m]['depois'].append(_imputar(m, xl[ok], v[xl][ok], xr, v[xr], xg, {}) - v[xg])
    ordem_res = {m: {k: round(float(np.sqrt(np.mean(np.concatenate(e) ** 2))), 2) for k, e in d.items()}
                 for m, d in ordem.items()}
    ordem_res['casos'] = len(ordem['linear']['antes'])
    return {'lacunas_por_tamanho': n, 'contexto_s': ctx_s, 'metodos': res, 'ordem_etapas': ordem_res}


def figura_imputacao(cmp):
    nomes = {'media_global': 'média\nglobal', 'media_regime': 'média\ndo regime', 'mediana_global': 'mediana\nglobal',
             'locf': 'LOCF', 'nocb': 'NOCB', 'linear': 'linear', 'spline_cubica': 'spline\ncúbica',
             'polinomio_grau9': 'polinômio\ngrau 9'}
    fig, ax = plt.subplots(figsize=(7.2, 2.9))
    larg = 0.8 / len(TAMANHOS_LACUNA)
    cores = ['#c6dbef', '#6baed6', '#2171b5', '#08306b']
    x = np.arange(len(METODOS_IMP))
    for j, L in enumerate(TAMANHOS_LACUNA):
        y = [cmp['metodos'][m][str(L)]['rmse'] for m in METODOS_IMP]
        ax.bar(x + (j - 1.5) * larg, y, larg, color=cores[j], label=f'lacuna {L} s')
    ax.set_yscale('log')
    ax.set_xticks(x, [nomes[m] for m in METODOS_IMP], fontsize=7.5)
    ax.set_ylabel('RMSE (mm/s, log)')
    ax.axhline(0.35, ls='--', lw=0.7, color='#b03a2e', label='ruído do sensor (σ = 0,35 mm/s)')
    ax.set_ylim(0.25, 60)
    ax.legend(fontsize=7, frameon=False, ncol=3, loc='upper left')
    fig.tight_layout()
    fig.savefig(os.path.join(SAIDA, 'f6_comparacao_imputacao.png')); plt.close(fig)


def versao_codigo():
    try:
        return subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], cwd=AQUI, text=True).strip()
    except Exception:
        return 'desconhecida'


def main():
    os.makedirs(SAIDA, exist_ok=True)
    rng = np.random.default_rng(SEMENTE)
    bruto = simular(rng)
    df, feat, eventos, log = pipeline(bruto)
    figuras(df, feat, eventos)
    cmp = comparar_imputacao(df, np.random.default_rng(SEMENTE + 1))
    figura_imputacao(cmp)
    log.append({'etapa': '8b_comparacao_imputacao', **cmp})

    auditoria = {
        'execucao': {'quando': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'commit_codigo': versao_codigo(),
                     'python': platform.python_version(), 'numpy': np.__version__, 'pandas': pd.__version__,
                     'scipy': scipy.__version__, 'semente': SEMENTE},
        'parametros': P,
        'etapas': log,
        'eventos': eventos,
        'sha256_tratado': sha256_df(df[['vib_bruto', 'vib_imputado', 'vib_filtrado', 'flag', 'imputacao']].reset_index()),
    }
    with open(os.path.join(SAIDA, 'auditoria.json'), 'w', encoding='utf-8') as fh:
        json.dump(auditoria, fh, ensure_ascii=False, indent=2, default=str)

    # Amostra (1 h em torno do impacto) no formato de saída por amostra
    cols = ['vib_bruto', 'vib_red_mm_s', 'corrente_a', 'temp_mancal_c', 'regime', 'flag', 'candidato',
            'mediana_local', 'vib_limpo', 'imputacao', 'vib_imputado', 'vib_filtrado']
    df.loc['2026-11-16T08:30:00Z':'2026-11-16T09:30:00Z', cols].round(3).to_csv(os.path.join(SAIDA, 'amostra_tratada.csv'))
    for e in log:
        print(json.dumps(e, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
