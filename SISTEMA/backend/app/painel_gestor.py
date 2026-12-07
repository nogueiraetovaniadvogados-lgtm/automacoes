# -*- coding: utf-8 -*-
"""PAINEL DO GESTOR AO VIVO (07/12/2026, pedido do Dr. Wagner: "pode ir no 1 e no 2").

1. ATIVIDADE REAL: o escritorio em pixel art (frontend/dist/painel-gestor.html) deixa de sortear tarefas e passa a
   mostrar o que os robos e agentes fizeram de verdade, lido de:
   - Agendador do Windows: estado de cada rotina (rodando agora, ultima e proxima execucao);
   - banco: controladoria_auto_log (triagem das publicacoes), controladoria_pecas (pecas na fila/redigindo/prontas),
     instagram_seguidores (leitura do Instagram) e painel_pedidos (pedidos feitos pelo painel);
   - logs/ das rotinas: a linha de resumo de cada rodada (vigia, controladoria, sync, CAPI).
   Nada e inventado: o que nao tem fonte aparece como "ainda nao ligado".

2. PEDIDOS AOS AGENTES: os botoes da Minha mesa viram pedidos reais.
   - "Produzir peca" poe a publicacao na MESMA fila da controladoria automatica (controladoria_pecas); quem redige
     e a rotina "Producao de pecas" (so roda no computador que tem as rotinas, o do Thiago).
   - roteiro, pauta, relatorio do Instagram, edicao de video e revisao de peca rodam o Claude Code da ASSINATURA
     (sem credito de API) com a skill certa, um pedido por vez, numa thread do proprio servidor. O resultado e um
     arquivo para aprovacao: nada e publicado, protocolado ou enviado a cliente.
"""
import glob
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
RAIZ = BACKEND.parents[1]
DB = str(BACKEND / 'sistema_esc.db')
LOGS = RAIZ / 'logs'
PRODUCAO = BACKEND / 'producao_painel'          # fora do git (ver .gitignore)
MARKETING = Path(os.environ.get('ESC_MARKETING_DIR', r'X:\Marketing'))
TIMEOUT_PEDIDO = 30 * 60
HORAS_EVENTOS = 48

# ------------------------------------------------------------------ robos reais (deploy/windows/instalar_tarefas.ps1)
ROBOS = {
    'sync': {'tarefa': 'Sync ADVBOX Infinitum', 'log': 'advbox-infinitum.log', 'script': 'SYNC/advbox_infinitum.py',
             'quando': 'Todo dia às 7h30'},
    'vigia': {'tarefa': 'Vigia de publicacoes', 'log': 'vigia-publicacoes.log', 'script': 'SYNC/vigia_publicacoes.py',
              'quando': 'De hora em hora, das 7h às 21h'},
    'triagem': {'tarefa': 'Controladoria automatica', 'log': 'controladoria-auto.log',
                'script': 'SYNC/controladoria_auto.py', 'quando': 'A cada 30 min, das 7h às 20h30'},
    'pecas': {'tarefa': 'Producao de pecas', 'log': 'controladoria-pecas.log', 'script': 'SYNC/controladoria_pecas.py',
              'quando': 'A cada 15 min, das 7h05 às 22h05'},
    'capi': {'tarefa': 'CAPI Meta (Infinitum)', 'log': 'capi-meta.log', 'script': 'SYNC/capi_infinitum.py',
             'quando': 'De hora em hora, das 7h17 às 23h17'},
}
SKILLS_TEO = ('ro-recurso-ordinario', 'contrarrazoes-ro', 'embargos-declaracao', 'razoes-finais')
DEPTO = {'lia': 'juridico', 'teo': 'juridico', 'nina': 'juridico', 'bento': 'juridico', 'clara': 'marketing',
         'duda': 'marketing', 'rui': 'marketing', 'mel': 'financeiro'}

# ------------------------------------------------------------------ pedidos que rodam uma skill
TIPOS = {
    'roteiro': {'agente': 'clara', 'skill': 'mkt-roteiro', 'nome': 'Roteiro', 'pasta': MARKETING / 'Roteiros',
                'obrig': ['tema']},
    'pauta': {'agente': 'clara', 'skill': 'mkt-pauta', 'nome': 'Pauta', 'pasta': MARKETING, 'obrig': []},
    'instagram': {'agente': 'rui', 'skill': 'mkt-instagram', 'nome': 'Relatório do Instagram', 'pasta': MARKETING,
                  'obrig': []},
    'video': {'agente': 'duda', 'skill': 'mkt-video', 'nome': 'Edição de vídeo', 'pasta': MARKETING / 'videos',
              'obrig': ['arquivo']},
    'revisao': {'agente': 'nina', 'skill': 'revisao-integral', 'nome': 'Revisão de peça', 'pasta': None,
                'obrig': ['arquivo']},
}


def _con():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS painel_pedidos (
        id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, agente TEXT, titulo TEXT, entrada TEXT,
        status TEXT DEFAULT 'fila', resumo TEXT, arquivo TEXT, erro TEXT, pedido_por TEXT, tentativas INTEGER DEFAULT 0,
        criado_em REAL, iniciado_em REAL, concluido_em REAL)""")
    return c


def _tem_tabela(c, nome):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nome,)).fetchone() is not None


def _hm(ts):
    return datetime.fromtimestamp(ts).strftime('%H:%M') if ts else ''


# ------------------------------------------------------------------ 1. estado das rotinas no Agendador
_rob_cache = {'em': 0, 'valor': None}
_rob_lock = threading.Lock()


def _ler_agendador():
    nomes = ','.join("'%s'" % r['tarefa'] for r in ROBOS.values())
    ps = ("$o=@(); foreach($n in @(%s)){ $t=Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue; "
          "if($t){ $i=$t|Get-ScheduledTaskInfo; $o+=[pscustomobject]@{nome=$n; estado=[string]$t.State; "
          "ultima=if($i.LastRunTime -and $i.LastRunTime.Year -gt 2000){$i.LastRunTime.ToString('s')}else{''}; "
          "proxima=if($i.NextRunTime){$i.NextRunTime.ToString('s')}else{''}; resultado=$i.LastTaskResult} } }; "
          "ConvertTo-Json -InputObject $o -Compress") % nomes
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True,
                       text=True, encoding='utf-8', errors='replace', timeout=40,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    dados = json.loads(r.stdout.strip() or '[]') if r.stdout.strip() else []
    if isinstance(dados, dict):
        dados = [dados]
    return {d['nome']: d for d in dados}


SYSTEMD = {'triagem': 'esc-controladoria-auto', 'pecas': 'esc-controladoria-pecas', 'vigia': 'esc-vigia-publicacoes'}


def _ler_systemd():
    """VPS (Linux): os timers esc-* fazem o papel do Agendador. Devolve no mesmo formato de _ler_agendador."""
    out = {}
    for k, unit in SYSTEMD.items():
        r = subprocess.run(['systemctl', 'show', unit + '.timer', unit + '.service', '-p',
                            'Id,ActiveState,UnitFileState,LoadState,LastTriggerUSec,NextElapseUSecRealtime'],
                           capture_output=True, text=True, timeout=15)
        blocos = [dict(ln.split('=', 1) for ln in b.splitlines() if '=' in ln) for b in r.stdout.strip().split('\n\n')]
        tm = next((b for b in blocos if b.get('Id', '').endswith('.timer')), {})
        sv = next((b for b in blocos if b.get('Id', '').endswith('.service')), {})
        if tm.get('LoadState') != 'loaded':
            continue

        def iso(v):
            try:
                return datetime.strptime(' '.join(v.split()[1:3]), '%Y-%m-%d %H:%M:%S').isoformat()
            except (ValueError, IndexError):
                return ''
        out[ROBOS[k]['tarefa']] = {
            'nome': ROBOS[k]['tarefa'], 'resultado': None,
            'estado': 'Running' if sv.get('ActiveState') in ('active', 'activating') else
                      'Ready' if tm.get('ActiveState') == 'active' else 'Disabled',
            'ultima': iso(tm.get('LastTriggerUSec', '')), 'proxima': iso(tm.get('NextElapseUSecRealtime', ''))}
    return out


def robos(cache_seg=45):
    """{id: {nome_tarefa, instalado, rodando, ultima, proxima, resultado, quando, script}}."""
    with _rob_lock:
        if _rob_cache['valor'] is not None and time.time() - _rob_cache['em'] < cache_seg:
            return _rob_cache['valor']
        try:
            ag, erro = (_ler_agendador() if os.name == 'nt' else _ler_systemd()), None
        except Exception as e:
            ag, erro = {}, str(e)[:150]
        out = {}
        for k, r in ROBOS.items():
            t = ag.get(r['tarefa'])
            out[k] = {'tarefa': r['tarefa'], 'quando': r['quando'], 'script': r['script'], 'instalado': bool(t),
                      'rodando': bool(t) and t.get('estado') == 'Running', 'ultima': (t or {}).get('ultima') or '',
                      'proxima': (t or {}).get('proxima') or '', 'resultado': (t or {}).get('resultado'),
                      'desativado': bool(t) and t.get('estado') == 'Disabled', 'erro': erro}
        _rob_cache.update(em=time.time(), valor=out)
        return out


# ------------------------------------------------------------------ 2. eventos reais
_RX_LOG = re.compile(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+ \w+ (.*)$')
_RX_CAB_WIN = re.compile(r'(\d{2})/(\d{2})/(\d{4})\D+(\d{1,2}):(\d{2}):(\d{2})')


def _cauda(nome, limite=300_000):
    f = LOGS / nome
    try:
        with open(f, 'rb') as h:
            h.seek(0, 2)
            n = h.tell()
            h.seek(max(0, n - limite))
            return h.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return []


def _ts(s):
    try:
        return datetime.strptime(s, '%Y-%m-%d %H:%M:%S').timestamp()
    except ValueError:
        return None


def _resumo_triagem(js):
    try:
        cont = json.loads(js)
    except ValueError:
        return js[:160]
    nomes = {'CONCLUIR': 'ciência', 'CADASTRAR': 'com prazo', 'HUMANO': 'para a equipe conferir',
             'IGNORAR': 'ignoradas'}
    partes = ['%d %s' % (v, nomes.get(k, k.lower())) for k, v in cont.items() if v]
    total = sum(v for v in cont.values() if isinstance(v, int))
    return 'triou %d publicação(ões): %s' % (total, ', '.join(partes)) if partes else 'nenhuma publicação pendente'


def _eventos_logs(corte):
    ev = []
    for linha in _cauda(ROBOS['vigia']['log']):
        m = _RX_LOG.match(linha)
        if m and m.group(2).startswith('resumo:'):
            ts = _ts(m.group(1))
            if ts and ts >= corte:
                ev.append({'em': ts, 'ator': 'vigia', 'porta': 'DJEN',
                           'texto': 'ronda no DJEN: ' + m.group(2)[len('resumo:'):].strip()})
    for linha in _cauda(ROBOS['triagem']['log']):
        m = _RX_LOG.match(linha)
        if m and m.group(2).startswith('resumo:'):
            ts = _ts(m.group(1))
            if ts and ts >= corte:
                js = m.group(2)[len('resumo:'):].split('| planilha')[0].strip()
                ev.append({'em': ts, 'ator': 'triagem', 'porta': 'DJEN', 'texto': _resumo_triagem(js)})
    # sync e CAPI: cabecalho com %DATE% %TIME% do Windows e o resumo nas linhas de baixo
    for chave, prefixo, porta, fmt in (('sync', '== ', 'INFINITUM', lambda s: 'sincronizou ' + s[3:].strip()),
                                       ('capi', 'eventos novos:', 'META', lambda s: 'mandou ao Meta: ' + s.strip())):
        ts = None
        for linha in _cauda(ROBOS[chave]['log']):
            m = _RX_CAB_WIN.search(linha) if (linha.startswith('=====') or linha.startswith('[')) else None
            if m:
                d, mo, a, h, mi, se = map(int, m.groups())
                try:
                    ts = datetime(a, mo, d, h, mi, se).timestamp()
                except ValueError:
                    ts = None
            elif ts and ts >= corte and linha.startswith(prefixo):
                ev.append({'em': ts, 'ator': chave, 'porta': porta, 'texto': fmt(linha)[:200]})
    return ev


def _agente_da_skill(skill):
    return 'teo' if (skill or '') in SKILLS_TEO else 'lia'


def _eventos_banco(c, corte):
    ev = []
    if _tem_tabela(c, 'controladoria_auto_log'):
        for r in c.execute('SELECT id, processo, acao, aplicado, detalhe, em FROM controladoria_auto_log WHERE em >= ? '
                           'ORDER BY em', (corte,)):
            proc = r['processo'] or 'sem número'
            if not r['aplicado']:
                txt = 'não conseguiu tratar a publicação do processo %s: %s' % (proc, (r['detalhe'] or '')[:120])
            elif r['acao'] == 'CONCLUIR':
                txt = 'deu ciência na publicação do processo %s (sem prazo para nós)' % proc
            elif r['acao'] == 'CADASTRAR':
                txt = 'cadastrou o prazo do processo %s e abriu a tarefa' % proc
            else:
                txt = '%s: processo %s' % (r['acao'].lower(), proc)
            ev.append({'em': r['em'], 'ator': 'bento', 'porta': 'INFINITUM', 'texto': txt, 'id': 'cal%s' % r['id']})
    if _tem_tabela(c, 'controladoria_pecas'):
        for r in c.execute('SELECT * FROM controladoria_pecas WHERE MAX(COALESCE(criado_em,0), COALESCE(iniciado_em,0), '
                           'COALESCE(concluido_em,0)) >= ?', (corte,)):
            ag, ato, proc = _agente_da_skill(r['skill']), (r['ato'] or 'peça').lower(), r['processo'] or ''
            if r['criado_em'] and r['criado_em'] >= corte:
                ev.append({'em': r['criado_em'], 'ator': 'pecas', 'porta': 'DJEN', 'id': 'pf%s' % r['id'],
                           'texto': 'pôs na fila: %s do processo %s' % (ato, proc)})
            if r['iniciado_em'] and r['iniciado_em'] >= corte:
                ev.append({'em': r['iniciado_em'], 'ator': ag, 'porta': 'DJEN', 'id': 'pi%s' % r['id'],
                           'texto': 'começou a redigir %s do processo %s' % (ato, proc)})
            if r['concluido_em'] and r['concluido_em'] >= corte:
                st = r['status']
                txt = ('deixou %s do processo %s pronta para a revisão do advogado' % (ato, proc) if st == 'pronta' else
                       'concluiu que não cabe peça no processo %s (parecer no card)' % proc if st == 'sem_peca' else
                       'não terminou %s do processo %s: %s' % (ato, proc, (r['erro'] or st or '')[:100]))
                ev.append({'em': r['concluido_em'], 'ator': ag, 'porta': 'INFINITUM', 'texto': txt,
                           'id': 'pc%s' % r['id'], 'revisao': st == 'pronta'})
    if _tem_tabela(c, 'instagram_seguidores'):
        for r in c.execute('SELECT dia, seguidores, em FROM instagram_seguidores WHERE em >= ?', (corte,)):
            ev.append({'em': r['em'], 'ator': 'rui', 'porta': 'META', 'id': 'ig%s' % r['dia'],
                       'texto': 'leu o Instagram: %s seguidores' % format(r['seguidores'] or 0, ',d').replace(',', '.')})
    for r in c.execute('SELECT * FROM painel_pedidos WHERE MAX(COALESCE(criado_em,0), COALESCE(concluido_em,0)) >= ?',
                       (corte,)):
        nome = TIPOS.get(r['tipo'], {}).get('nome', r['tipo'])
        if r['iniciado_em'] and r['iniciado_em'] >= corte:
            ev.append({'em': r['iniciado_em'], 'ator': r['agente'], 'id': 'qi%s' % r['id'],
                       'texto': 'começou: %s' % r['titulo'], 'origem': 'pedido por %s' % (r['pedido_por'] or 'painel')})
        if r['concluido_em'] and r['concluido_em'] >= corte:
            ok = r['status'] == 'pronto'
            ev.append({'em': r['concluido_em'], 'ator': r['agente'], 'id': 'qc%s' % r['id'], 'revisao': ok,
                       'texto': ('deixou para aprovação: %s' % r['titulo']) if ok else
                                ('não terminou %s: %s' % (nome.lower(), (r['erro'] or '')[:100]))})
    return ev


def eventos(horas=HORAS_EVENTOS):
    corte = time.time() - horas * 3600
    c = _con()
    try:
        ev = _eventos_banco(c, corte)
    finally:
        c.close()
    ev += _eventos_logs(corte)
    for e in ev:
        e.setdefault('id', '%s-%d-%s' % (e['ator'], int(e['em']), abs(hash(e['texto'])) % 10 ** 8))
        e['hora'] = _hm(e['em'])
    ev.sort(key=lambda e: e['em'])
    return ev[-200:]


def ocupados():
    """Quem esta trabalhando AGORA de verdade: pedido rodando ou peca sendo redigida."""
    c = _con()
    try:
        out = {}
        for r in c.execute("SELECT agente, titulo FROM painel_pedidos WHERE status='rodando'"):
            out[r['agente']] = r['titulo']
        if _tem_tabela(c, 'controladoria_pecas'):
            for r in c.execute("SELECT skill, ato, processo FROM controladoria_pecas WHERE status='escrevendo'"):
                out[_agente_da_skill(r['skill'])] = '%s do processo %s' % ((r['ato'] or 'peça').lower(), r['processo'])
        return out
    finally:
        c.close()


def estado():
    rb = robos()
    ev = eventos()
    hoje = datetime.combine(date.today(), datetime.min.time()).timestamp()
    cont = {}
    for e in ev:
        if e['em'] >= hoje:
            cont[e['ator']] = cont.get(e['ator'], 0) + 1
    ultima = {}
    for e in ev:
        ultima[e['ator']] = e['texto']
    return {'agora': time.time(), 'robos': rb, 'rotinas_nesta_maquina': any(r['instalado'] for r in rb.values()),
            'eventos': ev, 'hoje': cont, 'ultima': ultima, 'ocupados': ocupados(), 'pedidos': pedidos_recentes()}


# ------------------------------------------------------------------ 3. mesa do juridico (publicacoes reais)
def mesa_juridico(intims):
    from . import motor_tarefas as MT
    c = _con()
    try:
        pecas = {}
        if _tem_tabela(c, 'controladoria_pecas'):
            for r in c.execute('SELECT intimacao_id, status, caminho_y, link_drive, erro FROM controladoria_pecas'):
                pecas[r['intimacao_id']] = dict(r)
    finally:
        c.close()
    out = []
    for it in intims:
        m = it.get('motor') or {}
        if not m:
            continue
        skill = MT.skill_de_producao(m.get('ato') or '')
        sg = m.get('segredo') or None
        if not (skill or sg or m.get('vencimento')):
            continue
        out.append({'id': it.get('id'), 'processo': it.get('processo'), 'tribunal': it.get('tribunal'),
                    'data': str(it.get('data') or '')[:10], 'ato': m.get('ato') or it.get('tipo_comunicacao') or '',
                    'vencimento': m.get('vencimento'), 'fatal_interno': m.get('prazo_fatal_interno'),
                    'dias': m.get('dias'), 'contagem': m.get('contagem'), 'cliente': m.get('cliente'),
                    'avisos': (m.get('avisos') or [])[:6], 'skill': skill, 'agente': _agente_da_skill(skill) if skill else None,
                    'segredo': sg, 'peca': pecas.get(it.get('id'))})
    hoje = date.today().isoformat()

    def ordem(x):          # 1) prazo que ainda vai vencer, o mais proximo primeiro; 2) segredo; 3) vencidos, recentes primeiro
        v = str(x['fatal_interno'] or x['vencimento'] or '')
        if v >= hoje:
            return (0, v, '')
        if not v:
            return (1, '', str(x['data']))
        return (2, '', ''.join(chr(255 - ord(ch)) for ch in v))
    out.sort(key=ordem)
    return out[:40]


def pedir_peca(intims, intimacao_id, usuario):
    """Poe a publicacao na fila da rotina 'Producao de pecas' (a mesma da controladoria automatica)."""
    from . import motor_tarefas as MT
    rb = robos()
    if not rb['pecas']['instalado']:
        raise ValueError('A produção de peças roda no computador que tem as rotinas (o do Thiago). '
                         'Peça por lá, no Painel do Gestor daquela máquina.')
    it = next((x for x in intims if str(x.get('id')) == str(intimacao_id)), None)
    if not it or not it.get('motor'):
        raise ValueError('Publicação não encontrada entre as pendentes (ou ainda sem análise do motor).')
    m = it['motor']
    if m.get('segredo') and (m['segredo'] or {}).get('sem_acesso'):
        raise ValueError('Processo em segredo de justiça sem acesso aos autos: abra com o certificado do advogado '
                         'antes de pedir a peça.')
    c = _con()
    try:
        c.execute("""CREATE TABLE IF NOT EXISTS controladoria_pecas (
            id INTEGER PRIMARY KEY AUTOINCREMENT, intimacao_id INTEGER UNIQUE, processo TEXT, tribunal TEXT,
            cliente TEXT, parte_adversa TEXT, ato TEXT, skill TEXT, vencimento TEXT, fatal_interno TEXT,
            intimacao TEXT, motor TEXT, status TEXT DEFAULT 'fila', tentativas INTEGER DEFAULT 0,
            docx TEXT, caminho_y TEXT, link_drive TEXT, card_id TEXT, resumo TEXT, erro TEXT,
            criado_em REAL, iniciado_em REAL, concluido_em REAL)""")
        ja = c.execute('SELECT id, status FROM controladoria_pecas WHERE intimacao_id=?', (int(it['id']),)).fetchone()
        if ja:
            return {'id': ja['id'], 'status': ja['status'], 'ja_estava': True}
        cur = c.execute(
            'INSERT INTO controladoria_pecas (intimacao_id, processo, tribunal, cliente, parte_adversa, ato, skill, '
            'vencimento, fatal_interno, intimacao, motor, criado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
            (int(it['id']), it.get('processo'), it.get('tribunal'), m.get('cliente'), m.get('parte_adversa'),
             m.get('ato'), MT.skill_de_producao(m.get('ato') or ''), m.get('vencimento'), m.get('prazo_fatal_interno'),
             json.dumps(it, ensure_ascii=False, default=str), json.dumps(m, ensure_ascii=False, default=str),
             time.time()))
        c.commit()
        return {'id': cur.lastrowid, 'status': 'fila', 'ja_estava': False, 'pedido_por': usuario}
    finally:
        c.close()


# ------------------------------------------------------------------ 4. pedidos que rodam uma skill
def criar_pedido(tipo, entrada, usuario):
    t = TIPOS.get(tipo)
    if not t:
        raise ValueError('Tipo de pedido desconhecido.')
    entrada = {k: str(v).strip()[:500] for k, v in (entrada or {}).items() if v not in (None, '')}
    falta = [k for k in t['obrig'] if not entrada.get(k)]
    if falta:
        raise ValueError('Falta preencher: %s.' % ', '.join(falta))
    if entrada.get('arquivo') and not Path(entrada['arquivo']).is_file():
        raise ValueError('Não achei o arquivo %s neste computador.' % entrada['arquivo'])
    titulo = {'roteiro': lambda e: 'roteiro sobre %s' % e['tema'],
              'pauta': lambda e: 'pauta de conteúdo (%s)' % (e.get('periodo') or 'próximo mês'),
              'instagram': lambda e: 'relatório do Instagram (%s dias)' % (e.get('dias') or '7'),
              'video': lambda e: 'edição do vídeo %s' % (e.get('tema') or Path(e['arquivo']).stem),
              'revisao': lambda e: 'revisão de %s' % Path(e['arquivo']).name}[tipo](entrada)
    c = _con()
    try:
        cur = c.execute('INSERT INTO painel_pedidos (tipo, agente, titulo, entrada, pedido_por, criado_em) '
                        'VALUES (?,?,?,?,?,?)', (tipo, t['agente'], titulo[:200], json.dumps(entrada, ensure_ascii=False),
                                                 usuario, time.time()))
        c.commit()
        pid = cur.lastrowid
    finally:
        c.close()
    garantir_worker()
    return {'id': pid, 'titulo': titulo, 'agente': t['agente']}


def pedidos_recentes(n=15):
    c = _con()
    try:
        return [dict(r, entrada=None) for r in c.execute(
            'SELECT id, tipo, agente, titulo, status, resumo, arquivo, erro, pedido_por, criado_em, iniciado_em, '
            'concluido_em FROM painel_pedidos ORDER BY id DESC LIMIT ?', (n,))]
    finally:
        c.close()


def _claude_exe():
    exe = os.environ.get('ESC_CLAUDE_BIN')
    if exe and Path(exe).exists():
        return exe
    achados = sorted(glob.glob(str(Path.home() / '.vscode' / 'extensions' / 'anthropic.claude-code-*' /
                                   'resources' / 'native-binary' / 'claude.exe')), key=os.path.getmtime)
    return achados[-1] if achados else (shutil.which('claude') or 'claude')


def instrucao(p, entrada, work):
    t = TIPOS[p['tipo']]
    hoje = date.today()
    pasta = t['pasta'] if t['pasta'] and t['pasta'].exists() else work
    det = {
        'roteiro': 'Tema: %s\nFormato: %s\nÁrea: %s\nObservações: %s' % (
            entrada.get('tema'), entrada.get('formato') or 'Reels (vídeo curto) + legenda',
            entrada.get('area') or 'a do tema', entrada.get('obs') or '-'),
        'pauta': 'Período: %s\nObservações: %s' % (entrada.get('periodo') or 'próximo mês', entrada.get('obs') or '-'),
        'instagram': 'Período: últimos %s dias. Rode o comando da skill para ler os números; não invente nenhum.'
                     % (entrada.get('dias') or '7'),
        'video': 'Arquivo da transcrição/gravação: %s\nTema: %s\nObservações: %s' % (
            entrada.get('arquivo'), entrada.get('tema') or '-', entrada.get('obs') or '-'),
        'revisao': 'Peça a revisar: %s\nLeia o arquivo e devolva o parecer com STATUS. NÃO altere a peça original.'
                   % entrada.get('arquivo'),
    }[p['tipo']]
    return f"""Pedido feito pelo Painel do Gestor da Nogueira & Tovani por {p['pedido_por'] or 'equipe'} em {hoje:%d/%m/%Y}.
Use a skill {t['skill']} (leia .claude/skills/{t['skill']}/SKILL.md e siga à risca).

{det}

Regras deste pedido:
- O resultado é um ARQUIVO para aprovação humana. Salve em {pasta} com o nome no padrão
  "N&T - {hoje:%Y %m %d} - {t['nome']} - <tema curto>" (.docx se conseguir gerar; senão .md).
- NUNCA publique, poste, agende, protocole nem mande mensagem a ninguém; não mexa no Infinitum, ADVBOX ou Drive.
- Não invente número, jurisprudência nem dado de cliente; o que faltar, marque [CONFERIR: ...].
- Conteúdo de marketing passa pela revisão da skill mkt-revisao-oab antes de salvar (Provimento 205/2021).
- Não apague nem altere arquivo que não foi você que criou neste pedido.
Na ÚLTIMA linha da resposta escreva exatamente: ARQUIVO: <caminho completo do arquivo salvo>
Na penúltima, um resumo de no máximo 2 frases do que entregou."""


def rodar_pedido(p):
    entrada = json.loads(p['entrada'] or '{}')
    work = PRODUCAO / ('pedido_%s' % p['id'])
    work.mkdir(parents=True, exist_ok=True)
    texto = instrucao(p, entrada, work)
    (work / 'PEDIDO.md').write_text(texto, encoding='utf-8')
    env = dict(os.environ)
    env.pop('ANTHROPIC_API_KEY', None)                       # assinatura, nunca credito de API
    sem_plugin = json.dumps({'enabledPlugins': {'rubber-duck@anthropic-plugin-directory': False}})
    py = sys.executable                                     # Windows (.venv) ou VPS (venv/bin)
    cmd = [_claude_exe(), '-p', '--model', 'sonnet', '--permission-mode', 'acceptEdits', '--settings', sem_plugin,
           '--add-dir', str(work), '--allowedTools', 'Skill', 'Read', 'Write', 'Edit', 'Glob', 'Grep',
           'Bash(%s:*)' % py.replace('\\', '/'), 'Bash(python:*)']
    for extra in {MARKETING, Path(entrada['arquivo']).parent if entrada.get('arquivo') else None}:
        if extra and extra.exists():
            cmd[cmd.index('--allowedTools'):cmd.index('--allowedTools')] = ['--add-dir', str(extra)]
    with open(work / 'claude_log.txt', 'w', encoding='utf-8') as f:
        r = subprocess.run(cmd, input=texto.encode('utf-8'), stdout=f, stderr=subprocess.STDOUT, env=env,
                           cwd=str(RAIZ), timeout=TIMEOUT_PEDIDO, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    saida = (work / 'claude_log.txt').read_text(encoding='utf-8', errors='replace').strip()
    linhas = [ln.strip() for ln in saida.splitlines() if ln.strip()]
    arq = next((ln.split(':', 1)[1].strip().strip('`"') for ln in reversed(linhas) if ln.upper().startswith('ARQUIVO:')), '')
    resumo = next((ln for ln in reversed(linhas) if not ln.upper().startswith('ARQUIVO:')), '')[:400]
    if r.returncode != 0:
        raise RuntimeError('Claude Code saiu com código %s: %s' % (r.returncode, (linhas[-1] if linhas else '')[:200]))
    if not arq or not Path(arq).is_file():
        raise RuntimeError('o agente terminou sem salvar o arquivo (veja %s)' % (work / 'claude_log.txt'))
    return arq, resumo


_worker = {'thread': None}
_worker_lock = threading.Lock()


def _loop():
    c = _con()
    # pedido "rodando" de um servidor que caiu volta para a fila (ate 2 tentativas)
    c.execute("UPDATE painel_pedidos SET status='falhou', erro='servidor reiniciou no meio do pedido' "
              "WHERE status='rodando' AND tentativas >= 2")
    c.execute("UPDATE painel_pedidos SET status='fila' WHERE status='rodando'")
    c.commit()
    c.close()
    while True:
        try:
            c = _con()
            p = c.execute("SELECT * FROM painel_pedidos WHERE status='fila' ORDER BY id LIMIT 1").fetchone()
            if not p:
                c.close()
                time.sleep(5)
                continue
            c.execute("UPDATE painel_pedidos SET status='rodando', iniciado_em=?, tentativas=tentativas+1, erro=NULL "
                      "WHERE id=?", (time.time(), p['id']))
            c.commit()
            try:
                arq, resumo = rodar_pedido(p)
                c.execute("UPDATE painel_pedidos SET status='pronto', arquivo=?, resumo=?, concluido_em=? WHERE id=?",
                          (arq, resumo, time.time(), p['id']))
            except Exception as e:
                c.execute("UPDATE painel_pedidos SET status='falhou', erro=?, concluido_em=? WHERE id=?",
                          (str(e)[:500], time.time(), p['id']))
            c.commit()
            c.close()
        except Exception:
            time.sleep(15)


def garantir_worker():
    if os.environ.get('PAINEL_PEDIDOS_DESLIGADO') == '1':
        return
    with _worker_lock:
        t = _worker['thread']
        if t and t.is_alive():
            return
        t = threading.Thread(target=_loop, name='painel-pedidos', daemon=True)
        t.start()
        _worker['thread'] = t
