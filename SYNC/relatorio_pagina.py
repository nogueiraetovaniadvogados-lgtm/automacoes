# -*- coding: utf-8 -*-
"""PAGINA DO RELATORIO DA MANHA - Aprovado / Nao aprovado por item (novo modelo da controladoria, 07/12/2026).

Servidor minimo (so biblioteca padrao) em 127.0.0.1:8010, exposto pelo tunel do Cloudflare. So responde a
/r/<token>, com o token secreto de cada relatorio (SYNC/relatorio_manha.py); qualquer outro caminho e 404.

  GET  /r/<token>      pagina para celular
  POST /r/<token>      {"chave": ..., "decisao": "sim"|"nao", "obs": "..."}  -> grava a decisao no relatorio
"""
import html
import json
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import relatorio_manha as RM  # noqa: E402
import relatorio_aplicar as RA  # noqa: E402

PORTA = 8010
TRAVA = threading.Lock()
BLOCOS = [('prazo', 'Com prazo'), ('data', 'Audiência, perícia e sessão'),
          ('conferir', 'Para conferir'), ('mero', 'Mero expediente')]

CSS = """
*{box-sizing:border-box}body{margin:0;font:16px/1.45 -apple-system,Segoe UI,Roboto,sans-serif;background:#f4f4f5;color:#1f1f1f}
header{background:#BB0F18;color:#fff;padding:16px}header h1{margin:0;font-size:19px}header p{margin:4px 0 0;font-size:14px;opacity:.92}
main{padding:12px;max-width:720px;margin:auto}h2{font-size:15px;text-transform:uppercase;letter-spacing:.04em;color:#555;margin:22px 4px 8px}
.c{background:#fff;border-radius:10px;padding:14px;margin-bottom:12px;box-shadow:0 1px 2px #0002;border-left:5px solid #bbb}
.c.u{border-left-color:#BB0F18}.c.ok{border-left-color:#1a7f37}.c.no{border-left-color:#b35900}
.p{font-weight:600;font-size:15px;word-break:break-all}.m{font-size:13px;color:#666;margin-top:2px}
.s{margin:10px 0;padding:10px;background:#f7f7f8;border-radius:8px;font-size:15px}
.r{font-size:13px;color:#444;margin:6px 0}.f{font-size:12px;color:#888}
.tag{display:inline-block;font-size:11px;font-weight:700;color:#fff;background:#BB0F18;border-radius:4px;padding:1px 6px;margin-right:6px}
.b{display:flex;gap:8px;margin-top:10px}.b button{flex:1;padding:12px;font-size:16px;border-radius:8px;border:1px solid #ccc;background:#fff}
.b .sim.on{background:#1a7f37;color:#fff;border-color:#1a7f37}.b .nao.on{background:#b35900;color:#fff;border-color:#b35900}
textarea{width:100%;min-height:70px;margin-top:8px;font:inherit;padding:8px;border-radius:8px;border:1px solid #ccc;display:none}
.salvar{display:none;margin-top:6px;width:100%;padding:10px;border:0;border-radius:8px;background:#333;color:#fff;font-size:15px}
.st{font-size:13px;margin-top:6px;color:#1a7f37}details summary{font-size:13px;color:#555;cursor:pointer;margin-top:6px}
.obs{background:#fff4e5;border-radius:10px;padding:12px;margin-bottom:12px;font-size:14px}
.vazio{color:#777;font-size:14px;margin:4px}.fe{background:#eee;padding:10px;border-radius:8px;font-size:14px;margin-bottom:12px}
"""

JS = """
async function decidir(ch, d){
  const c=document.getElementById('c'+ch), t=c.querySelector('textarea'), s=c.querySelector('.salvar');
  c.querySelector('.sim').classList.toggle('on', d==='sim'); c.querySelector('.nao').classList.toggle('on', d==='nao');
  if(d==='nao'){t.style.display='block'; s.style.display='block'; t.focus(); return;}
  t.style.display='none'; s.style.display='none'; await gravar(ch, 'sim', '');
}
async function gravar(ch, d, obs){
  const c=document.getElementById('c'+ch), st=c.querySelector('.st');
  if(d==='nao' && obs===undefined){ obs=c.querySelector('textarea').value.trim();
    if(!obs){ st.style.color='#b35900'; st.textContent='Escreva a observação antes de salvar.'; return; } }
  st.style.color='#555'; st.textContent='Salvando...';
  try{
    const r=await fetch(location.pathname,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({chave:c.dataset.chave,decisao:d,obs:obs||''})});
    const j=await r.json(); if(!r.ok) throw new Error(j.erro||r.status);
    c.classList.remove('ok','no'); c.classList.add(d==='sim'?'ok':'no');
    st.style.color='#1a7f37'; st.textContent=(d==='sim'?'Aprovado':'Não aprovado, observação registrada')+' às '+j.em;
  }catch(e){ st.style.color='#BB0F18'; st.textContent='Não salvou: '+e.message; }
}
"""


def _e(s):
    return html.escape(str(s or ''))


def _br(d):
    return RM._br(d)


def pagina(rel):
    fechado = bool(rel.get('fechado'))
    aplic = RA.carregar_aplic(rel['id'])
    gerado = datetime.fromisoformat(rel['gerado_em'])
    total = len(rel['itens'])
    feitos = sum(1 for i in rel['itens'] if i['chave'] in rel['decisoes'])
    p = ['<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">',
         '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">',
         '<title>Publicações de %s</title><style>%s</style></head><body>' % (gerado.strftime('%d/%m'), CSS),
         '<header><h1>Publicações de %s</h1><p>%d item(ns) · %d validado(s) · prazo: %s</p></header><main>'
         % (gerado.strftime('%d/%m/%Y'), total, feitos, _e(rel['limite_txt']))]
    if fechado:
        p.append('<div class="fe">Este relatório foi encerrado em %s. O que não foi validado seguiu a sugestão.</div>'
                 % _e(rel['fechado'].replace('T', ' ')[:16]))
    if rel.get('obs_anteriores'):
        p.append('<div class="obs"><b>Observações do relatório anterior</b> (Não aprovado):<ul>')
        for o in rel['obs_anteriores']:
            p.append('<li>%s %s: %s</li>' % (_e(o.get('processo')), _e(o.get('cliente')), _e(o.get('obs'))))
        p.append('</ul></div>')
    if not total:
        p.append('<p class="vazio">Nenhuma publicação nova desde o relatório anterior.</p>')
    for n, (bloco, titulo) in enumerate(BLOCOS):
        itens = [(k, i) for k, i in enumerate(rel['itens']) if i['bloco'] == bloco]
        if not itens:
            continue
        p.append('<h2>%s (%d)</h2>' % (titulo, len(itens)))
        for k, i in itens:
            d = rel['decisoes'].get(i['chave']) or {}
            cls = 'c' + (' u' if i.get('urgente') else '') + \
                  (' ok' if d.get('decisao') in ('sim', 'sistema') else ' no' if d.get('decisao') == 'nao' else '')
            p.append('<div class="%s" id="c%d" data-chave="%s">' % (cls, k, _e(i['chave'])))
            tags = '<span class="tag">URGENTE</span>' if i.get('urgente') else ''
            p.append('<div class="p">%s%s</div>' % (tags, _e(i.get('processo'))))
            meta = [x for x in (i.get('cliente'), i.get('ato'), i.get('tribunal'),
                                'disp. %s' % _br(i['data']) if i.get('data') else '') if x]
            p.append('<div class="m">%s</div>' % _e(' · '.join(meta)))
            if i.get('vencimento') and bloco != 'mero':
                p.append('<div class="r"><b>Prazo fatal:</b> %s%s</div>' % (
                    _br(i['vencimento']), ' · interno %s' % _br(i['fatal_interno']) if i.get('fatal_interno') else ''))
            p.append('<div class="s"><b>Sugestão:</b> %s<br><small>%s</small></div>'
                     % (_e(i.get('sugestao')), _e(RA.o_que_aprovar_faz(i)[1])))
            if i.get('ja_feito'):
                p.append('<div class="r"><b>Já feito pelo sistema:</b> %s</div>' % _e(i['ja_feito']))
            if i.get('contato_cliente'):
                p.append('<div class="r"><b>Pedir ao cliente:</b> %s</div>' % _e(i['contato_cliente']))
            if i.get('resumo'):
                p.append('<details><summary>Teor</summary><div class="r">%s</div></details>' % _e(i['resumo']))
            if i.get('link'):
                p.append('<div class="f"><a href="%s" target="_blank" rel="noopener">Abrir no tribunal</a></div>'
                         % _e(i['link']))
            p.append('<div class="f">Fonte: %s</div>' % _e(', '.join(i.get('fontes') or [])))
            ap = aplic.get(i['chave']) or {}
            st = ''
            if d.get('decisao') == 'sim':
                st = 'Aprovado'
            elif d.get('decisao') == 'nao':
                st = 'Não aprovado: %s' % d.get('obs')
            elif d.get('decisao') == 'sistema':
                st = 'Seguiu a sugestão (sem validação no prazo)'
            if ap.get('ok'):
                st += ' · Feito: %s%s' % (ap.get('resultado'), (' (entendi: %s)' % ap['entendi']) if ap.get('entendi') else '')
            elif ap:
                st += ' · Não aplicou ainda: %s' % ap.get('resultado')
            if not fechado and not ap.get('ok'):
                p.append('<div class="b"><button class="sim%s" onclick="decidir(%d,\'sim\')">Aprovado</button>'
                         '<button class="nao%s" onclick="decidir(%d,\'nao\')">Não aprovado</button></div>'
                         % (' on' if d.get('decisao') == 'sim' else '', k, ' on' if d.get('decisao') == 'nao' else '', k))
                p.append('<textarea placeholder="O que fazer no lugar da sugestão?">%s</textarea>' % _e(d.get('obs')))
                p.append('<button class="salvar" onclick="gravar(%d,\'nao\')">Salvar observação</button>' % k)
            p.append('<div class="st">%s</div></div>' % _e(st))
    p.append('</main><script>%s</script></body></html>' % JS)
    return ''.join(p)


class H(BaseHTTPRequestHandler):
    server_version = 'relatorio'
    sys_version = ''

    def _token(self):
        partes = self.path.split('?')[0].strip('/').split('/')
        return partes[1] if len(partes) == 2 and partes[0] == 'r' and len(partes[1]) >= 20 else None

    def _resp(self, cod, corpo, tipo='text/html; charset=utf-8'):
        b = corpo.encode('utf-8')
        self.send_response(cod)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Robots-Tag', 'noindex')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(b)

    def _json(self, cod, obj):
        self._resp(cod, json.dumps(obj, ensure_ascii=False), 'application/json; charset=utf-8')

    def do_GET(self):
        tk = self._token()
        rel = RM.por_token(tk) if tk else None
        if not rel:
            return self._resp(404, 'Não encontrado.')
        self._resp(200, pagina(rel))

    def do_POST(self):
        tk = self._token()
        if not tk:
            return self._json(404, {'erro': 'não encontrado'})
        try:
            n = min(int(self.headers.get('Content-Length') or 0), 20000)
            dado = json.loads(self.rfile.read(n) or b'{}')
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {'erro': 'pedido inválido'})
        if dado.get('decisao') not in ('sim', 'nao'):
            return self._json(400, {'erro': 'decisão inválida'})
        obs = str(dado.get('obs') or '').strip()[:2000]
        if dado['decisao'] == 'nao' and not obs:
            return self._json(400, {'erro': 'falta a observação'})
        with TRAVA:
            rel = RM.por_token(tk)
            if not rel:
                return self._json(404, {'erro': 'não encontrado'})
            if rel.get('fechado'):
                return self._json(409, {'erro': 'relatório já encerrado'})
            if (RA.carregar_aplic(rel['id']).get(dado.get('chave')) or {}).get('ok'):
                return self._json(409, {'erro': 'esta decisão já foi aplicada'})
            if dado.get('chave') not in {i['chave'] for i in rel['itens']}:
                return self._json(400, {'erro': 'item desconhecido'})
            em = datetime.now()
            rel['decisoes'][dado['chave']] = {'decisao': dado['decisao'], 'obs': obs,
                                              'em': em.isoformat(timespec='seconds')}
            RM.salvar(rel)
        self._json(200, {'ok': True, 'em': em.strftime('%H:%M')})

    def log_message(self, fmt, *args):     # nao grava o token no log
        RM.log.info('%s %s', self.command, self.path.split('/r/')[0] + ('/r/***' if '/r/' in self.path else ''))


def main():
    srv = ThreadingHTTPServer(('127.0.0.1', PORTA), H)
    RM.log.info('pagina do relatorio em http://127.0.0.1:%d/r/<token>', PORTA)
    srv.serve_forever()


if __name__ == '__main__':
    main()
