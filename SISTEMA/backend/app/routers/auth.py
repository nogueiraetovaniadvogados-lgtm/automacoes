"""Auth + gestao de usuarios (login e-mail/senha, JWT proprio)."""
import asyncio
import hashlib
import os
import secrets
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db, Usuario
from ..security import hash_senha, verificar_senha, criar_token
from ..deps import usuario_atual, requer_admin

router = APIRouter(prefix='/api/auth', tags=['auth'])

PAPEIS_VALIDOS = {'admin', 'advogado', 'usuario'}

# ---- Rate limit de login (anti forca-bruta) — in-memory, por IP e por e-mail ----
# Limite por E-MAIL baixo (barra forca-bruta numa conta). Por IP generoso, pra nao
# travar o escritorio inteiro quando todos saem por um IP so (NAT).
_LOGIN_FALHAS: dict[str, list[float]] = {}
_LOGIN_LIMITE_EMAIL = 8
_LOGIN_LIMITE_IP = 30
_LOGIN_JANELA = 900        # 15 minutos


def _cliente_ip(request: Request) -> str:
    xff = request.headers.get('x-forwarded-for', '')
    if xff:
        return xff.split(',')[0].strip()
    return request.client.host if request.client else 'desconhecido'


def _rate_contar(chave: str) -> int:
    agora = time.time()
    recentes = [t for t in _LOGIN_FALHAS.get(chave, []) if agora - t < _LOGIN_JANELA]
    if recentes:
        _LOGIN_FALHAS[chave] = recentes
    else:
        _LOGIN_FALHAS.pop(chave, None)
    return len(recentes)


def _rate_registrar_falha(*chaves: str) -> None:
    agora = time.time()
    for c in chaves:
        _LOGIN_FALHAS.setdefault(c, []).append(agora)


def _rate_limpar(*chaves: str) -> None:
    for c in chaves:
        _LOGIN_FALHAS.pop(c, None)


# ============================================================
# MODELS
# ============================================================
class LoginRequest(BaseModel):
    email: str  # sem EmailStr: o admin local usa @local.test (dominio reservado)
    senha: str


class NovoUsuario(BaseModel):
    nome: str
    email: EmailStr
    senha: str
    papel: str = 'usuario'
    acesso_financeiro: bool = False


class EditarUsuario(BaseModel):
    nome: Optional[str] = None
    papel: Optional[str] = None
    acesso_financeiro: Optional[bool] = None
    ativo: Optional[bool] = None


class TrocarSenha(BaseModel):
    senha_atual: str
    nova_senha: str


class ResetSenha(BaseModel):
    nova_senha: str


# ============================================================
# LOGIN / PERFIL
# ============================================================
@router.post('/login')
async def login(payload: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    email = payload.email.lower().strip()
    chave_ip = 'ip:' + _cliente_ip(request)
    chave_email = 'email:' + email
    # trava anti forca-bruta: bloqueia se estourou o limite por e-mail (conta) ou por IP
    if _rate_contar(chave_email) >= _LOGIN_LIMITE_EMAIL or _rate_contar(chave_ip) >= _LOGIN_LIMITE_IP:
        raise HTTPException(429, 'Muitas tentativas de login. Aguarde alguns minutos e tente de novo.',
                            headers={'Retry-After': str(_LOGIN_JANELA)})

    res = await db.execute(select(Usuario).where(Usuario.email == email))
    user = res.scalar_one_or_none()
    if user is None or not verificar_senha(payload.senha, user.senha_hash):
        _rate_registrar_falha(chave_ip, chave_email)
        raise HTTPException(401, 'E-mail ou senha invalidos')
    if not user.ativo:
        raise HTTPException(403, 'Usuario desativado. Fale com o administrador.')

    _rate_limpar(chave_ip, chave_email)   # login ok zera o contador
    user.ultimo_login = datetime.utcnow()
    await db.commit()

    token = criar_token(user.email, user.papel, user.nome)
    return {'token': token, 'usuario': user.to_dict()}


@router.get('/me')
async def me(user: Usuario = Depends(usuario_atual)):
    return user.to_dict()


@router.post('/trocar-senha')
async def trocar_senha(
    payload: TrocarSenha,
    user: Usuario = Depends(usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    if not verificar_senha(payload.senha_atual, user.senha_hash):
        raise HTTPException(400, 'Senha atual incorreta')
    if len(payload.nova_senha) < 6:
        raise HTTPException(400, 'A nova senha deve ter ao menos 6 caracteres')
    user.senha_hash = hash_senha(payload.nova_senha)
    await db.commit()
    return {'ok': True}


# ============================================================
# GESTAO DE USUARIOS (somente admin)
# ============================================================
@router.get('/usuarios')
async def listar_usuarios(admin: Usuario = Depends(requer_admin), db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Usuario).order_by(Usuario.nome))
    return {'items': [u.to_dict() for u in res.scalars().all()]}


@router.post('/usuarios')
async def criar_usuario(
    payload: NovoUsuario,
    admin: Usuario = Depends(requer_admin),
    db: AsyncSession = Depends(get_db),
):
    if payload.papel not in PAPEIS_VALIDOS:
        raise HTTPException(400, f'Papel invalido. Use: {", ".join(PAPEIS_VALIDOS)}')
    if len(payload.senha) < 6:
        raise HTTPException(400, 'A senha deve ter ao menos 6 caracteres')
    email = payload.email.lower().strip()
    existe = await db.execute(select(Usuario).where(Usuario.email == email))
    if existe.scalar_one_or_none():
        raise HTTPException(409, 'Ja existe usuario com esse e-mail')

    user = Usuario(
        nome=payload.nome.strip(),
        email=email,
        senha_hash=hash_senha(payload.senha),
        papel=payload.papel,
        acesso_financeiro=payload.acesso_financeiro or payload.papel == 'admin',
        ativo=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user.to_dict()


@router.patch('/usuarios/{user_id}')
async def editar_usuario(
    user_id: int,
    payload: EditarUsuario,
    admin: Usuario = Depends(requer_admin),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(Usuario, user_id)
    if not user:
        raise HTTPException(404, 'Usuario nao encontrado')
    # Blindagem: nao deixa o admin se auto-desativar nem se rebaixar (evita travar o acesso)
    if user.id == admin.id:
        if payload.ativo is False:
            raise HTTPException(400, 'Voce nao pode desativar o seu proprio usuario')
        if payload.papel is not None and payload.papel != 'admin':
            raise HTTPException(400, 'Voce nao pode rebaixar o seu proprio usuario admin')
    if payload.nome is not None:
        user.nome = payload.nome.strip()
    if payload.papel is not None:
        if payload.papel not in PAPEIS_VALIDOS:
            raise HTTPException(400, 'Papel invalido')
        user.papel = payload.papel
    if payload.acesso_financeiro is not None:
        user.acesso_financeiro = payload.acesso_financeiro
    if payload.ativo is not None:
        user.ativo = payload.ativo
    # admin sempre tem financeiro
    if user.papel == 'admin':
        user.acesso_financeiro = True
    await db.commit()
    return user.to_dict()


@router.post('/usuarios/{user_id}/reset-senha')
async def reset_senha(
    user_id: int,
    payload: ResetSenha,
    admin: Usuario = Depends(requer_admin),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(Usuario, user_id)
    if not user:
        raise HTTPException(404, 'Usuario nao encontrado')
    if len(payload.nova_senha) < 6:
        raise HTTPException(400, 'A senha deve ter ao menos 6 caracteres')
    user.senha_hash = hash_senha(payload.nova_senha)
    await db.commit()
    return {'ok': True}


# ============================================================
# ESQUECI MINHA SENHA (01/12/2026): link de uso unico por e-mail
# ============================================================
# Fluxo: a tela de login pede o e-mail -> se houver usuario ativo com ele, sai um e-mail com um
# link /redefinir-senha.html?t=<token> valido por RESET_VALIDADE_MIN; a pessoa escolhe a senha nova.
# - a resposta e a MESMA exista ou nao o e-mail (ninguem descobre quem tem conta);
# - no banco fica so o SHA-256 do token; o token em si so existe no e-mail;
# - usar o link apaga todos os outros links pendentes da pessoa.
RESET_VALIDADE_MIN = 60
_RESET_LIMITE = 3            # pedidos por e-mail (e 10 por IP) na janela de 15 min
_RESET_PEDIDOS: dict[str, list[float]] = {}
_MSG_PEDIDO = ('Se o e-mail estiver cadastrado, enviamos um link para criar uma senha nova. '
               'Confira a caixa de entrada e o spam. O link vale por %d minutos.' % RESET_VALIDADE_MIN)


class EsqueciSenha(BaseModel):
    email: str


class RedefinirSenha(BaseModel):
    token: str
    nova_senha: str


def _email_esc():
    """Modulo de e-mail do escritorio (INTEGRACOES/email_esc.py), com o .env central no ambiente."""
    raiz = Path(__file__).resolve().parents[4]
    try:
        from dotenv import load_dotenv
        load_dotenv(os.getenv('ESC_CONFIG_ENV') or str(raiz / 'config' / '.env'))
    except Exception:
        pass
    if str(raiz / 'INTEGRACOES') not in sys.path:
        sys.path.insert(0, str(raiz / 'INTEGRACOES'))
    import email_esc
    return email_esc


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


async def _tabela_reset(db: AsyncSession):
    await db.execute(text(
        'CREATE TABLE IF NOT EXISTS senha_reset ('
        ' id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER NOT NULL,'
        ' token_hash TEXT NOT NULL UNIQUE, expira_em TEXT NOT NULL,'
        ' criado_em TEXT NOT NULL, ip TEXT)'))


def _reset_estourou(*chaves_limites) -> bool:
    agora = time.time()
    estourou = False
    for chave, limite in chaves_limites:
        recentes = [t for t in _RESET_PEDIDOS.get(chave, []) if agora - t < _LOGIN_JANELA]
        _RESET_PEDIDOS[chave] = recentes + [agora]
        estourou = estourou or len(recentes) >= limite
    return estourou


def _base_url(request: Request) -> str:
    """Endereco que a pessoa usou para abrir o sistema (o link do e-mail volta para o mesmo lugar)."""
    fixo = (os.getenv('PUBLIC_BASE_URL') or '').strip().rstrip('/')
    if fixo:
        return fixo
    origem = request.headers.get('origin') or ''
    if origem.startswith('http'):
        return origem.rstrip('/')
    return str(request.base_url).rstrip('/')


def _corpo_email(nome: str, link: str):
    primeiro = (nome or '').split(' ')[0] or 'Olá'
    txt = ('%s,\n\nRecebemos um pedido para redefinir a sua senha do sistema do escritório.\n\n'
           'Para criar uma senha nova, abra o link abaixo (vale por %d minutos e só pode ser usado uma vez):\n%s\n\n'
           'Se não foi você que pediu, ignore este e-mail: a sua senha atual continua valendo.\n'
           % (primeiro, RESET_VALIDADE_MIN, link))
    html = ('<div style="font-family:Montserrat,Arial,sans-serif;font-size:15px;color:#222;max-width:520px">'
            '<p>%s,</p><p>Recebemos um pedido para redefinir a sua senha do sistema do escritório.</p>'
            '<p style="margin:28px 0"><a href="%s" style="background:#BB0F18;color:#fff;text-decoration:none;'
            'padding:12px 22px;border-radius:6px;font-weight:600">Criar senha nova</a></p>'
            '<p style="font-size:13px;color:#555">O link vale por %d minutos e só pode ser usado uma vez.<br>'
            'Se não foi você que pediu, ignore este e-mail: a sua senha atual continua valendo.</p>'
            '<p style="font-size:12px;color:#888;word-break:break-all">%s</p></div>'
            % (primeiro, link, RESET_VALIDADE_MIN, link))
    return txt, html


@router.post('/esqueci-senha')
async def esqueci_senha(payload: EsqueciSenha, request: Request, db: AsyncSession = Depends(get_db)):
    email = (payload.email or '').lower().strip()
    if '@' not in email:
        raise HTTPException(400, 'Informe o e-mail que você usa para entrar no sistema.')
    mod = _email_esc()
    if not mod.backend_disponivel():
        # nao revela nada sobre o usuario: so diz que o escritorio ainda nao liberou o envio
        raise HTTPException(503, 'O envio de e-mail do sistema ainda não está configurado. '
                                 'Peça ao administrador para redefinir a sua senha.')
    ip = _cliente_ip(request)
    if _reset_estourou(('email:' + email, _RESET_LIMITE), ('ip:' + ip, 10)):
        raise HTTPException(429, 'Muitos pedidos seguidos. Aguarde alguns minutos e tente de novo.')

    res = await db.execute(select(Usuario).where(Usuario.email == email))
    user = res.scalar_one_or_none()
    if user is None or not user.ativo:
        return {'ok': True, 'mensagem': _MSG_PEDIDO}

    token = secrets.token_urlsafe(32)
    agora = datetime.utcnow()
    await _tabela_reset(db)
    await db.execute(text('DELETE FROM senha_reset WHERE expira_em < :agora'), {'agora': agora.isoformat()})
    await db.execute(text(
        'INSERT INTO senha_reset (usuario_id, token_hash, expira_em, criado_em, ip) '
        'VALUES (:u, :h, :e, :c, :ip)'),
        {'u': user.id, 'h': _hash_token(token), 'e': (agora + timedelta(minutes=RESET_VALIDADE_MIN)).isoformat(),
         'c': agora.isoformat(), 'ip': ip})
    await db.commit()

    link = '%s/redefinir-senha.html?t=%s' % (_base_url(request), token)
    txt, html = _corpo_email(user.nome, link)
    ok, erro = await asyncio.to_thread(mod.enviar, user.email, 'Redefinir a sua senha do sistema',
                                       txt, html, None, None, None, True)
    if not ok:
        print('[esqueci-senha] falha ao enviar para usuario %s: %s' % (user.id, erro), flush=True)
        raise HTTPException(502, 'Não consegui enviar o e-mail agora. Tente de novo em alguns minutos '
                                 'ou peça ao administrador para redefinir a sua senha.')
    return {'ok': True, 'mensagem': _MSG_PEDIDO}


@router.post('/redefinir-senha')
async def redefinir_senha(payload: RedefinirSenha, db: AsyncSession = Depends(get_db)):
    if len(payload.nova_senha or '') < 6:
        raise HTTPException(400, 'A nova senha deve ter ao menos 6 caracteres')
    await _tabela_reset(db)
    linha = (await db.execute(text(
        'SELECT id, usuario_id, expira_em FROM senha_reset WHERE token_hash = :h'),
        {'h': _hash_token(payload.token or '')})).first()
    invalido = 'Este link é inválido ou já foi usado. Peça um novo em "Esqueci minha senha".'
    if not linha:
        raise HTTPException(400, invalido)
    if linha.expira_em < datetime.utcnow().isoformat():
        await db.execute(text('DELETE FROM senha_reset WHERE id = :i'), {'i': linha.id})
        await db.commit()
        raise HTTPException(400, 'Este link expirou. Peça um novo em "Esqueci minha senha".')
    user = await db.get(Usuario, linha.usuario_id)
    if not user or not user.ativo:
        raise HTTPException(400, invalido)
    user.senha_hash = hash_senha(payload.nova_senha)
    await db.execute(text('DELETE FROM senha_reset WHERE usuario_id = :u'), {'u': user.id})
    await db.commit()
    _rate_limpar('email:' + user.email)   # destrava o login, se estava bloqueado por tentativas
    return {'ok': True, 'email': user.email}
