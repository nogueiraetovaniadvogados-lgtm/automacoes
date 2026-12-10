# -*- coding: utf-8 -*-
"""Painel do Gestor ao vivo (07/12/2026): atividade real dos robos e agentes + pedidos aos agentes.
Logica em app/painel_gestor.py; a tela e frontend/dist/painel-gestor.html."""
import asyncio

from fastapi import APIRouter, Body, Depends, HTTPException

from ..database import Usuario
from ..deps import usuario_atual
from .. import painel_gestor as PG

router = APIRouter(prefix='/api/painel-gestor', tags=['painel-gestor'])


def _intims():
    from .controladoria import cache_get
    return (cache_get('intimacoes') or {}).get('intimacoes') or []


def _quem(user):
    return getattr(user, 'nome', None) or getattr(user, 'email', None) or 'equipe'


@router.get('/estado')
async def estado(user: Usuario = Depends(usuario_atual)):
    """Robos (Agendador), eventos reais das ultimas 48 h, quem esta ocupado e os pedidos recentes."""
    PG.garantir_worker()
    return await asyncio.to_thread(PG.estado)


@router.get('/mesa-juridico')
async def mesa_juridico(user: Usuario = Depends(usuario_atual)):
    itens = await asyncio.to_thread(PG.mesa_juridico, _intims())
    rb = await asyncio.to_thread(PG.robos)
    return {'itens': itens, 'producao_nesta_maquina': rb['pecas']['instalado']}


@router.post('/peca')
async def pedir_peca(dados: dict = Body(...), user: Usuario = Depends(usuario_atual)):
    try:
        return await asyncio.to_thread(PG.pedir_peca, _intims(), dados.get('intimacao_id'), _quem(user))
    except ValueError as e:
        raise HTTPException(409, str(e))


@router.post('/pedidos')
async def criar_pedido(dados: dict = Body(...), user: Usuario = Depends(usuario_atual)):
    try:
        return await asyncio.to_thread(PG.criar_pedido, dados.get('tipo'), dados.get('entrada') or {}, _quem(user))
    except ValueError as e:
        raise HTTPException(400, str(e))
