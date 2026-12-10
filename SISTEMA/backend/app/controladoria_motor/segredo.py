# -*- coding: utf-8 -*-
"""Processo em SEGREDO DE JUSTICA na controladoria (pedido do Dr. Wagner, 07/12/2026).

O DJEN do processo sigiloso traz so "Processo Sigiloso. Para visualizacao do documento, consulte os autos
digitais": sem ato e sem prazo. Os autos so abrem no SYNC quando o tribunal entrega o processo pelo acesso
do advogado (certificado A1 no cofre do SYNC); senao o SYNC responde 403 e a carteira marca
`segredo_sem_acesso`.

Regras:
  - nunca descartar a publicacao e nunca inventar prazo;
  - a tarefa sai como "SEGREDO DE JUSTICA - conferir nos autos", com o numero, o link do tribunal e o aviso
    "abrir com certificado do advogado";
  - sem prazo lido, a conferencia vence no proximo dia util (tarefa interna, nao e prazo processual);
  - com prazo lido no texto da publicacao, o prazo e sugerido normalmente e a marca continua.

Bateria: python -m app.controladoria_motor.segredo
"""
import re

ROTULO = 'SEGREDO DE JUSTIÇA — conferir nos autos'
AVISO_CERTIFICADO = 'abrir com certificado do advogado'

# Consulta de cada tribunal (o processo em segredo so abre logado com o certificado do advogado da causa)
_LINKS = {
    'TJRS': 'https://eproc1g.tjrs.jus.br/eproc/',
    'TJRJ': 'https://tjrj.pje.jus.br/1g/login.seam',
    'TJMT': 'https://pje.tjmt.jus.br/pje/login.seam',
    'TJMG': 'https://pje.tjmg.jus.br/pje/login.seam',
    'TJSC': 'https://eproc1g.tjsc.jus.br/eproc/',
    'TRF3': 'https://pje1g.trf3.jus.br/pje/login.seam',
}


def _digitos(s):
    return re.sub(r'\D', '', str(s or ''))


def link_tribunal(numero, tribunal):
    """Endereco de consulta do processo no tribunal ('' se nao souber)."""
    trib = str(tribunal or '').upper().strip()
    d = _digitos(numero)
    if trib == 'TJSP' and len(d) == 20:
        if d[0] == '4':                       # numeracao 4xxxxxx: processo do eproc do TJSP
            return 'https://eproc1g.tjsp.jus.br/eproc/'
        cnj = '%s-%s.%s.%s.%s.%s' % (d[:7], d[7:9], d[9:13], d[13], d[14:16], d[16:])
        if d[16:] == '0000':                  # origem 0000: segundo grau
            return 'https://esaj.tjsp.jus.br/cposg/open.do'
        return ('https://esaj.tjsp.jus.br/cpopg/search.do?cbPesquisa=NUMPROC&dadosConsulta.tipoNuProcesso=UNIFICADO'
                '&numeroDigitoAnoUnificado=%s&foroNumeroUnificado=%s&dadosConsulta.valorConsultaNuUnificado=%s'
                % (cnj[:15], d[16:], cnj))
    m = re.match(r'TRT(\d{1,2})$', trib)
    if m:
        return 'https://pje.trt%s.jus.br/primeirograu/login.seam' % m.group(1)
    return _LINKS.get(trib, '')


def info(it, carteira=None, motivo_autos=None, sigiloso=False):
    """None se o processo nao esta em segredo; senao {sem_acesso, motivo, link, rotulo, aviso}.
    carteira: o processo na carteira do SYNC (segredo_justica, segredo_sem_acesso);
    motivo_autos: o que a leitura dos autos gravou (motor_teor_autos.motivo);
    sigiloso: a publicacao e so o aviso de sigilo do DJEN."""
    carteira = carteira or {}
    nega_403 = str(motivo_autos or '').upper().startswith('SEGREDO')
    if not (sigiloso or carteira.get('segredo_justica') or nega_403):
        return None
    sem_acesso = bool(carteira.get('segredo_sem_acesso') or nega_403)
    if sem_acesso:
        motivo = 'o tribunal ainda nao liberou os autos pelo certificado do escritorio (SYNC: %s)' % (
            carteira.get('segredo_sem_acesso') or 'acesso negado')
    elif carteira.get('segredo_justica'):
        motivo = 'autos abertos no SYNC pelo certificado do escritorio'
    else:
        motivo = 'a publicacao so traz o aviso de sigilo'
    numero = it.get('processo') or ''
    link = link_tribunal(numero, it.get('tribunal')) or it.get('link') or ''
    aviso = '%s. Proc. %s (%s): %s; %s%s.' % (ROTULO, numero, it.get('tribunal') or '?', motivo, AVISO_CERTIFICADO,
                                               (' em ' + link) if link else '')
    return {'sem_acesso': sem_acesso, 'motivo': motivo, 'link': link, 'rotulo': ROTULO, 'aviso': aviso}


def erro_e_segredo(e):
    """A excecao da leitura dos autos e o 403 de segredo do SYNC (e nao uma falha passageira)?"""
    t = str(getattr(e, 'detail', '') or e).lower()
    return '403' in t and 'segredo' in t


def _bateria():
    ok = True

    def caso(nome, cond):
        nonlocal ok
        ok = ok and bool(cond)
        print('%s %s' % ('OK  ' if cond else 'FALHA', nome))

    it = {'processo': '1022777-48.2026.8.26.0002', 'tribunal': 'TJSP', 'link': 'https://djen/x'}
    caso('processo comum nao e segredo', info(it, {}) is None)
    s = info(it, {'segredo_justica': True, 'segredo_sem_acesso': 'sem_prova'}, sigiloso=True)
    caso('sem acesso pela carteira', s and s['sem_acesso'] and 'sem_prova' in s['motivo'])
    caso('rotulo e certificado no aviso', s and ROTULO in s['aviso'] and AVISO_CERTIFICADO in s['aviso'])
    caso('link e-SAJ 1o grau', 'cpopg/search.do' in s['link'] and '1022777-48.2026.8.26.0002' in s['link'])
    caso('403 gravado vale como sem acesso', info(it, {}, 'SEGREDO SEM ACESSO (403 do SYNC)')['sem_acesso'])
    caso('autos abertos', info(it, {'segredo_justica': True})['sem_acesso'] is False)
    caso('eproc TJSP', link_tribunal('4009931-76.2025.8.26.0003', 'TJSP').startswith('https://eproc1g.tjsp'))
    caso('TJSP 2o grau', 'cposg' in link_tribunal('2292106-55.2026.8.26.0000', 'TJSP'))
    caso('TRT3', link_tribunal('0000161-73.2015.5.03.0002', 'TRT3') == 'https://pje.trt3.jus.br/primeirograu/login.seam')
    caso('tribunal sem link cai no DJEN', info({'processo': '1', 'tribunal': 'XYZ', 'link': 'https://djen/x'},
                                                sigiloso=True)['link'] == 'https://djen/x')
    caso('403 reconhecido', erro_e_segredo(Exception('SYNC 403: {"detail":"Processo em segredo de justiça: ..."}')))
    caso('502 qualquer nao e segredo', not erro_e_segredo(Exception('SYNC 502: bad gateway')))
    print('TUDO OK' if ok else 'HA FALHAS')
    return ok


if __name__ == '__main__':
    _bateria()
