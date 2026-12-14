"""Contratos assinados no ZapSign (fonte oficial da meta do SDR).

Conta só CONTRATOS (não procuração nem declaração) com todas as assinaturas concluídas,
separados em Família, Motoristas (trabalhista de motorista) e Outros (não entram na meta).
Só LÊ a API do ZapSign. Token: ZAPSIGN_API_TOKEN no config\\.env do kit.

Uso (na pasta do kit):
  .venv\\Scripts\\python .claude\\skills\\sdr-manha\\zapsign.py            (contratos do mês)
  .venv\\Scripts\\python .claude\\skills\\sdr-manha\\zapsign.py --hoje
  .venv\\Scripts\\python .claude\\skills\\sdr-manha\\zapsign.py --gravar <caminho.json>  (sistema central: grava o arquivo que a SDR lê)
  .venv\\Scripts\\python .claude\\skills\\sdr-manha\\zapsign.py --amostra  (mostra nomes de documentos, para conferir a classificação)
"""
import datetime as dt
import os
import re
import sys

import requests

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(KIT, 'config', '.env'))
    load_dotenv(os.path.join(KIT, 'config', 'zapsign.env'))
except ImportError:
    pass

BASE = os.getenv('ZAPSIGN_API_BASE', 'https://api.zapsign.com.br/api/v1').rstrip('/')
NAO_CONTRATO = re.compile(r'procura|declara|hipossufic|substabelec|termo de|inicial|peti[cç][aã]o', re.I)
E_CONTRATO = re.compile(r'contrato|honor', re.I)
# Área: lida no título e na cláusula do objeto do PDF do contrato
TRABALHISTA = re.compile(r'\d{7}-\d{2}\.\d{4}\.5\.\d{2}\.|sindicato|trabalhist|reclama[cç][aã]o trabalhista|'
                         r'preposto|rescis[aã]o|\bCLT\b|motorist|acidente de trabalho|doen[cç]a ocupacional', re.I)
MOTORISTA = re.compile(r'motorist|caminhoneir|carreteir|transporte rodovi[aá]rio|\bTRC\b|aplicativo de transporte', re.I)
FAMILIA = re.compile(r'alimento|aliment[ií]cia|pens[aã]o|guarda|visita|aliena[cç][aã]o parental|div[oó]rcio|'
                     r'invent[aá]rio|partilha|ITCMD|uni[aã]o est[aá]vel|fam[ií]lia', re.I)


class ZapSignErro(Exception):
    pass


def _get(caminho, params=None):
    token = os.getenv('ZAPSIGN_API_TOKEN')
    if not token:
        raise ZapSignErro('ZAPSIGN_API_TOKEN não está no config\\.env')
    r = requests.get(f'{BASE}{caminho}', params=params or {}, timeout=30,
                     headers={'Authorization': f'Bearer {token}'})
    if r.status_code != 200:
        raise ZapSignErro(f'ZapSign {caminho} -> HTTP {r.status_code}: {r.text[:200]}')
    return r.json()


def _data(s):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone().date()
    except ValueError:
        return None


def listar_documentos(desde):
    """Documentos criados a partir de ~90 dias antes de `desde` (contrato criado antes e assinado no mês)."""
    limite = desde - dt.timedelta(days=90)
    docs, pagina = [], 1
    while True:
        dados = _get('/docs/', {'page': pagina, 'sort_order': 'desc'})
        res = dados.get('results') or []
        docs += res
        if not dados.get('next') or not res or all((_data(d.get('created_at')) or limite) < limite for d in res):
            break
        pagina += 1
    return docs


def _cache():
    import json
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import diario
    p = os.path.join(diario.base(), 'dados', 'zapsign_areas_v2.json')
    try:
        with open(p, encoding='utf-8') as f:
            return p, json.load(f)
    except (OSError, ValueError):
        return p, {}


def _texto_pdf(url):
    import io
    import pypdf
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    txt = ' '.join((pg.extract_text() or '') for pg in pypdf.PdfReader(io.BytesIO(r.content)).pages[:3])
    return re.sub(r'\s+', ' ', txt)


def area_do_texto(txt):
    """Família | Motoristas | Outros (trabalhista que não é motorista, ex.: defesa de empresa) | Não classificado.
    A área sai do título + cláusula do objeto; "motorista" é procurado no contrato inteiro (ex.: profissão)."""
    m = re.search(r'(do objeto|objeto d[oe]|cl[aá]usula primeira)(.{0,600})', txt, re.I)
    trecho = txt[:500] + ' ' + (m.group(0) if m else txt[:1500])
    if TRABALHISTA.search(trecho):
        return 'Motoristas' if MOTORISTA.search(txt) else 'Outros'
    if FAMILIA.search(trecho):
        return 'Família'
    return 'Não classificado'


def classificar(nome):
    """Só pelo nome: None = não é contrato; senão 'a verificar' (a área sai do PDF)."""
    if not E_CONTRATO.search(nome or '') or NAO_CONTRATO.search(nome or ''):
        return None
    return 'a verificar'


def data_assinatura(doc):
    """Dia em que a última assinatura foi feita (o contrato ficou completo)."""
    det = _get(f"/docs/{doc['token']}/")
    signers = det.get('signers') or []
    if not signers or any(s.get('status') != 'signed' for s in signers):
        return None
    datas = [_data(s.get('signed_at')) for s in signers if s.get('signed_at')]
    return max(datas) if datas else _data(det.get('last_update_at'))


def arquivo_central():
    """Arquivo gravado pelo sistema central (Dr. Wagner) com os contratos do mês."""
    for raiz in ('X:\\', 'Y:\\'):
        p = os.path.join(raiz, 'Comercial NTM', 'SDR', 'contratos_zapsign.json')
        if os.path.exists(p):
            return p
    return None


def ler_central(so_hoje=False):
    import json
    p = arquivo_central()
    if not p:
        return None
    with open(p, encoding='utf-8') as f:
        d = json.load(f)
    hoje = dt.date.today()
    if d.get('mes') != f'{hoje:%Y-%m}':
        return None
    lista = [(dt.date.fromisoformat(c['data']), c['area'], c.get('nome', '')) for c in d.get('contratos', [])]
    if so_hoje:
        lista = [x for x in lista if x[0] == hoje]
    out = {'Família': 0, 'Motoristas': 0, 'Outros': 0, 'Não classificado': 0, 'lista': sorted(lista),
           'atualizado_em': d.get('atualizado_em')}
    for _, a, _ in lista:
        out[a] = out.get(a, 0) + 1
    return out


def gravar_central(caminho):
    """Roda no sistema central: consulta o ZapSign e grava o JSON que a máquina da SDR lê."""
    import json
    c = contratos()
    dados = {'atualizado_em': dt.datetime.now().isoformat(timespec='seconds'),
             'mes': f'{dt.date.today():%Y-%m}',
             'familia': c['Família'], 'motoristas': c['Motoristas'], 'outros': c['Outros'],
             'nao_classificado': c['Não classificado'],
             'contratos': [{'data': f'{q:%Y-%m-%d}', 'area': a, 'nome': n} for q, a, n in c['lista']]}
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    tmp = caminho + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)
    return dados


def contratos(mes_de=None, so_hoje=False):
    """{'Família': n, 'Motoristas': n, 'Outros': n, 'Não classificado': n, 'lista': [(data, área, nome)]}

    Na máquina da SDR (sem token): lê o arquivo do sistema central. Com token: consulta a API.
    """
    if not os.getenv('ZAPSIGN_API_TOKEN') and mes_de is None:
        c = ler_central(so_hoje)
        if c is None:
            raise ZapSignErro('arquivo contratos_zapsign.json do mês não encontrado em Comercial NTM\\SDR')
        return c
    hoje = dt.date.today()
    inicio = (mes_de or hoje).replace(day=1)
    out = {'Família': 0, 'Motoristas': 0, 'Outros': 0, 'Não classificado': 0, 'lista': []}
    cache_p, cache = _cache()
    mudou = False
    for d in listar_documentos(inicio):
        if d.get('deleted') or d.get('status') != 'signed':
            continue
        if not classificar(d.get('name')):
            continue
        quando = data_assinatura(d)
        if not quando or quando < inicio or (quando.year, quando.month) != (inicio.year, inicio.month):
            continue
        if so_hoje and quando != hoje:
            continue
        if d['token'] not in cache:
            try:
                det = _get(f"/docs/{d['token']}/")
                cache[d['token']] = area_do_texto(_texto_pdf(det.get('signed_file') or det.get('original_file')))
                mudou = True
            except Exception:
                cache[d['token']] = 'Não classificado'
        area = cache[d['token']]
        out[area] += 1
        out['lista'].append((quando, area, d.get('name', '')))
    out['lista'].sort()
    if mudou:
        import json
        os.makedirs(os.path.dirname(cache_p), exist_ok=True)
        with open(cache_p, 'w', encoding='utf-8') as f:
            json.dump(cache, f, ensure_ascii=False, indent=1)
    return out


def main():
    if '--gravar' in sys.argv:
        destino = sys.argv[sys.argv.index('--gravar') + 1]
        d = gravar_central(destino)
        print(f"Gravado {destino}: Família {d['familia']} · Motoristas {d['motoristas']} · Outros {d['outros']} · "
              f"Não classificado {d['nao_classificado']}")
        return
    if '--amostra' in sys.argv:
        for d in [x for x in listar_documentos(dt.date.today().replace(day=1)) if classificar(x.get('name'))][:15]:
            det = _get(f"/docs/{d['token']}/")
            try:
                area = area_do_texto(_texto_pdf(det.get('signed_file') or det.get('original_file')))
            except Exception as e:
                area = f'erro: {e}'
            print(f"{d.get('status'):8} | {str(d.get('created_at'))[:10]} | {area:16} | {d.get('name')}")
        return
    c = contratos(so_hoje='--hoje' in sys.argv)
    print(f"Contratos assinados ({'hoje' if '--hoje' in sys.argv else 'no mês'}): "
          f"Família {c['Família']} · Motoristas {c['Motoristas']} · Outros {c['Outros']} · "
          f"Não classificado {c['Não classificado']}")
    for quando, area, nome in c['lista']:
        print(f'  {quando:%d/%m} | {area} | {nome}')


if __name__ == '__main__':
    main()
