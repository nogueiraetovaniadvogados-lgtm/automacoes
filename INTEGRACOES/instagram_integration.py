"""
Integracao com a API de publicacao do Instagram (Content Publishing API).

Token: System User com instagram_basic + instagram_content_publish.
Guardado em config/.env como INSTAGRAM_TOKEN (NAO e o mesmo META_ADS_TOKEN,
que serve so para anuncios e nao tem escopo organico).

Exigencias da API (nao sao escolha nossa):
  - imagem tem que ser JPEG, em URL publica HTTPS (nao aceita upload de arquivo)
  - carrossel tem de 2 a 10 itens
  - a publicacao e IMEDIATA: nao existe agendamento nativo aqui.
    Quem segura a hora e o cron que chama publicar_agenda.py.
  - nao existe endpoint para apagar post. Remocao e manual, no app.

Funcoes principais:
  get_token()                                  -> str | None
  descobrir_conta()                            -> {id, username} | None
  cota_publicacao(ig_id)                       -> int   (posts ja feitos em 24h)
  publicar_carrossel(ig_id, urls, legenda)     -> media_id | None

Endpoints (Graph API v27; a v21 foi desligada e o Meta ja respondia como v27):
  POST /{ig_id}/media           (item do carrossel e container do carrossel)
  POST /{ig_id}/media_publish   (publica o container)
  GET  /{container_id}?fields=status_code
"""
import os
import sys
import time
import logging
import requests

log = logging.getLogger('integracoes.instagram')

BASE = 'https://graph.facebook.com/v27.0'

# quanto esperamos um container ficar pronto antes de desistir
TIMEOUT_CONTAINER = 120
INTERVALO_CHECAGEM = 5


def get_token():
    """Retorna o token de publicacao do .env. None se ausente."""
    tok = os.getenv('INSTAGRAM_TOKEN')
    if not tok:
        log.warning('INSTAGRAM_TOKEN ausente no config/.env')
    return tok


def _req(metodo, path, params=None, dados=None):
    """Chamada na Graph API com token. Retorna dict (json) ou {} em erro."""
    tok = get_token()
    if not tok:
        return {}
    try:
        if metodo == 'GET':
            params = dict(params or {})
            params['access_token'] = tok
            r = requests.get(f'{BASE}/{path}', params=params, timeout=60)
        else:
            dados = dict(dados or {})
            dados['access_token'] = tok
            r = requests.post(f'{BASE}/{path}', data=dados, timeout=120)
    except Exception as e:
        log.warning(f'{metodo} {path}: {e}')
        return {}
    if r.status_code not in (200, 201):
        log.warning(f'{metodo} {path} {r.status_code}: {r.text[:300]}')
        return {}
    return r.json() or {}


# ============================================================
# CONTA
# ============================================================

def descobrir_conta():
    """
    Retorna {'id': ..., 'username': ...} da conta do Instagram, ou None.

    Prefere o INSTAGRAM_ID do .env: o @wpcasalda.ia e ativo direto do BM 01
    (ID 17841401041699896), entao nao dependemos de achar o vinculo com Pagina.
    So cai na varredura das Paginas se o ID nao estiver configurado.
    """
    ig_id = os.getenv('INSTAGRAM_ID')
    if ig_id:
        d = _req('GET', ig_id, {'fields': 'id,username'})
        if d.get('id'):
            return {'id': d['id'], 'username': d.get('username', '')}
        log.warning(f'INSTAGRAM_ID={ig_id} nao pode ser lido com este token '
                    f'(falta instagram_basic?). Tentando pelas Paginas.')

    d = _req('GET', 'me/accounts', {'fields': 'name,instagram_business_account{id,username}'})
    for pagina in d.get('data', []):
        ig = pagina.get('instagram_business_account')
        if ig:
            log.info(f"IG encontrado: @{ig.get('username')} (pagina {pagina.get('name')})")
            return {'id': ig['id'], 'username': ig.get('username', '')}
    log.warning('Nenhuma conta do Instagram vinculada as Paginas deste token')
    return None


def cota_publicacao(ig_id):
    """Quantos posts ja foram publicados nas ultimas 24h (limite da API: 50)."""
    d = _req('GET', f'{ig_id}/content_publishing_limit', {'fields': 'quota_usage'})
    dados = d.get('data') or [{}]
    return int(dados[0].get('quota_usage', 0))


# ============================================================
# PUBLICACAO
# ============================================================

def _criar_item(ig_id, image_url):
    """Cria um item de carrossel (uma imagem). Retorna o id do container."""
    d = _req('POST', f'{ig_id}/media', dados={
        'image_url': image_url,
        'is_carousel_item': 'true',
    })
    return d.get('id')


def _criar_container(ig_id, filhos, legenda):
    """Cria o container do carrossel com os itens ja criados."""
    d = _req('POST', f'{ig_id}/media', dados={
        'media_type': 'CAROUSEL',
        'children': ','.join(filhos),
        'caption': legenda,
    })
    return d.get('id')


def _aguardar(container_id, timeout=TIMEOUT_CONTAINER):
    """
    Espera o container ficar FINISHED. A API processa a imagem de forma
    assincrona; publicar antes da hora da erro.
    Retorna True se ficou pronto.
    """
    limite = time.time() + timeout
    while time.time() < limite:
        d = _req('GET', container_id, {'fields': 'status_code,status'})
        st = d.get('status_code')
        if st == 'FINISHED':
            return True
        if st in ('ERROR', 'EXPIRED'):
            log.warning(f'Container {container_id} falhou: {st} - {d.get("status")}')
            return False
        time.sleep(INTERVALO_CHECAGEM)
    log.warning(f'Container {container_id} nao ficou pronto em {timeout}s')
    return False


def publicar_carrossel(ig_id, urls, legenda):
    """
    Publica um carrossel AGORA. urls = lista de 2 a 10 JPEGs em HTTPS publico.
    Retorna o id da midia publicada, ou None se falhou em qualquer etapa.
    """
    if not (2 <= len(urls) <= 10):
        log.warning(f'Carrossel precisa de 2 a 10 imagens (recebeu {len(urls)})')
        return None

    filhos = []
    for i, url in enumerate(urls, 1):
        item = _criar_item(ig_id, url)
        if not item:
            log.warning(f'Falhou ao criar o item {i} ({url})')
            return None
        filhos.append(item)
        log.info(f'  item {i}/{len(urls)} criado: {item}')

    container = _criar_container(ig_id, filhos, legenda)
    if not container:
        log.warning('Falhou ao criar o container do carrossel')
        return None

    if not _aguardar(container):
        return None

    d = _req('POST', f'{ig_id}/media_publish', dados={'creation_id': container})
    media_id = d.get('id')
    if media_id:
        log.info(f'Publicado: {media_id}')
    else:
        log.warning('Container pronto mas a publicacao falhou')
    return media_id


# ============================================================
# METRICAS (painel de marketing, 07/12/2026) - so leitura
# ============================================================
# Token: INSTAGRAM_TOKEN; sem ele, o META_ADS_TOKEN (System User do BM), que ja le seguidores e total de
# posts. Alcance, visualizacoes e posts da semana exigem instagram_basic + instagram_manage_insights no
# token: sem elas o Meta responde (#10) e o painel mostra o que falta, nunca um numero inventado.

FALTA_PERMISSAO = ('Falta liberar instagram_basic e instagram_manage_insights no token do Meta '
                   '(Business Manager > Usuarios do sistema > gerar token com essas permissoes)')


def _token_leitura():
    return (os.getenv('INSTAGRAM_TOKEN') or os.getenv('META_ADS_TOKEN') or '').strip()


def _ler(path, params):
    """(json, erro): a mensagem do Meta volta em erro, para a tela mostrar."""
    tok = _token_leitura()
    if not tok:
        return None, 'sem token (INSTAGRAM_TOKEN ou META_ADS_TOKEN no config/.env)'
    try:
        r = requests.get(f'{BASE}/{path}', params=dict(params, access_token=tok), timeout=30)
        j = r.json()
    except Exception as e:
        return None, 'Meta fora do ar: %s' % str(e)[:120]
    if r.status_code != 200 or 'error' in j:
        msg = (j.get('error') or {}).get('message') if isinstance(j, dict) else str(j)[:200]
        if '(#10)' in str(msg) or 'permission' in str(msg).lower():
            return None, FALTA_PERMISSAO
        return None, 'Meta: %s' % str(msg)[:200]
    return j, ''


def _id_conta():
    ig = (os.getenv('INSTAGRAM_ID') or '').strip()
    if ig:
        return ig, ''
    # o token alcanca mais de uma Pagina (07/12/2026: tambem a pessoal do Dr. Wagner): escolher pelo @ do escritorio
    alvo = (os.getenv('INSTAGRAM_USUARIO') or 'nogueiraetovani').lstrip('@').lower()
    j, erro = _ler('me/accounts', {'fields': 'instagram_business_account{id,username}'})
    contas = [p['instagram_business_account'] for p in (j or {}).get('data') or []
              if (p.get('instagram_business_account') or {}).get('id')]
    for c in contas:
        if str(c.get('username') or '').lower() == alvo:
            return c['id'], ''
    if contas:
        return None, 'o token nao alcanca @%s (alcanca: %s); defina INSTAGRAM_ID ou INSTAGRAM_USUARIO' % (
            alvo, ', '.join('@%s' % c.get('username') for c in contas))
    return None, erro or 'nenhuma conta do Instagram ligada as Paginas deste token'


def metricas(dias=7):
    """{conta, seguidores, posts_total, periodo_dias, alcance, visualizacoes, interacoes, posts_periodo,
    faltando: [..]}. Campo que nao veio fica None e o motivo vai em faltando."""
    import time as _t
    out = {'conta': None, 'seguidores': None, 'posts_total': None, 'periodo_dias': dias, 'alcance': None,
           'visualizacoes': None, 'interacoes': None, 'posts_periodo': None, 'posts': [], 'faltando': []}
    ig, erro = _id_conta()
    if not ig:
        out['faltando'].append(erro)
        return out
    j, erro = _ler(ig, {'fields': 'username,followers_count,media_count'})
    if j:
        out.update(conta=j.get('username'), seguidores=j.get('followers_count'), posts_total=j.get('media_count'))
    else:
        out['faltando'].append(erro)
    fim = int(_t.time())
    ini = fim - dias * 86400
    # A Meta aceita no maximo 30 dias por pedido: periodos maiores sao somados em janelas de 30
    # (o alcance somado conta a mesma pessoa mais de uma vez; a tela avisa).
    janela, ate = 30 * 86400, fim
    while ate > ini:
        de = max(ini, ate - janela)
        j, erro = _ler(f'{ig}/insights', {'metric': 'reach,views,total_interactions', 'period': 'day',
                                         'metric_type': 'total_value', 'since': de, 'until': ate})
        if j:
            for m in j.get('data') or []:
                v = (m.get('total_value') or {}).get('value')
                chave = {'reach': 'alcance', 'views': 'visualizacoes', 'total_interactions': 'interacoes'}.get(m.get('name'))
                if chave and v is not None:
                    out[chave] = (out[chave] or 0) + v
        elif erro not in out['faltando']:
            out['faltando'].append(erro)
        ate = de
    out['alcance_somado'] = dias > 30
    j, erro = _ler(f'{ig}/media', {'fields': 'timestamp,media_type,like_count,comments_count,permalink,caption',
                                  'limit': 50})
    if j is not None:
        corte = _t.strftime('%Y-%m-%d', _t.gmtime(ini))
        todos = j.get('data') or []
        posts = [p for p in todos if str(p.get('timestamp') or '')[:10] >= corte]
        fmt = lambda ps: [{'data': str(p.get('timestamp') or '')[:10], 'tipo': p.get('media_type'),
                           'curtidas': p.get('like_count'), 'comentarios': p.get('comments_count'),
                           'link': p.get('permalink'), 'legenda': str(p.get('caption') or '')[:90]} for p in ps]
        out['posts_periodo'] = len(posts)
        out['posts'] = fmt(posts)
        out['ultimo_post'] = str(todos[0].get('timestamp') or '')[:10] if todos else None
        out['posts_recentes'] = fmt(todos[:6])        # os ultimos publicados, mesmo fora do periodo
    elif erro not in out['faltando']:
        out['faltando'].append(erro)
    return out


if __name__ == '__main__':
    # smoke test: so leitura, nao publica nada
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    envp = os.path.join(os.path.dirname(__file__), '..', 'config', '.env')
    if os.path.exists(envp):
        for linha in open(envp, encoding='utf-8', errors='ignore'):
            linha = linha.strip()
            if '=' in linha and not linha.startswith('#'):
                k, v = linha.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    if sys.argv[1:2] == ['metricas']:
        # python INTEGRACOES/instagram_integration.py metricas [dias]  -> JSON (usado pela skill mkt-instagram)
        import json
        print(json.dumps(metricas(int(sys.argv[2]) if len(sys.argv) > 2 else 7), ensure_ascii=False, indent=1))
        sys.exit(0)
    print('Token presente:', bool(get_token()))
    conta = descobrir_conta()
    if conta:
        print(f"Conta: @{conta['username']} (id {conta['id']})")
        print('Posts nas ultimas 24h:', cota_publicacao(conta['id']), '/ 50')
    else:
        print('Nenhuma conta do Instagram acessivel com este token.')
