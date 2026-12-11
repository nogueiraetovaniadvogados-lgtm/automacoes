"""Monta o kit da equipe: pasta com as skills do Claude + timbrado + Infinitum, SEM o painel.

Uso:  python deploy/montar_kit_equipe.py [--destino C:\\AUTOMACOES\\equipe]

A pasta de destino e recriada a cada vez (menos config/.env, .venv e modelos/, que ficam).
Copia so a lista abaixo; nada de SISTEMA/frontend, backend do painel, SYNC/, deploy/ ou banco.
"""
import argparse
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
MOLDES = RAIZ / 'deploy' / 'kit_equipe'

# fora do kit: o que depende do painel (banco sistema_esc.db / token do Instagram) e o que grava ou envia
# (kit-contratacao cria pasta, mexe no card e manda pela ZapSign). Equipe = Claude + Infinitum so consulta.
SKILLS_FORA = {'mkt-instagram', 'kit-contratacao'}

ARQUIVOS = [
    'SISTEMA/backend/app/__init__.py',
    'SISTEMA/backend/app/juridico/__init__.py',
    'SISTEMA/backend/app/juridico/peca_engine.py',
    'SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md',
    'INTEGRACOES/infinitum_integration.py',
    'INTEGRACOES/sync_integration.py',
    'INTEGRACOES/escritorio_config.py',
]

MOLDES_PARA = {
    'CLAUDE.md': 'CLAUDE.md',
    'LEIA-ME.md': 'LEIA-ME.md',
    'requirements.txt': 'requirements.txt',
    'instalar.bat': 'instalar.bat',
    'env.example': 'config/.env.example',
    'gitignore': '.gitignore',
    'settings.json': '.claude/settings.json',
    'perfil_sessao.py': '.claude/hooks/perfil_sessao.py',
}

PRESERVAR = {'config', '.venv', '.git', 'CLAUDE.local.md'}
MODELOS = Path('SISTEMA/backend/app/juridico/modelos')


def copiar(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--destino', default=str(RAIZ.parent / 'automacoes-equipe'))
    dest = Path(ap.parse_args().destino).resolve()
    if dest == RAIZ or RAIZ in dest.parents:
        sys.exit('destino nao pode ficar dentro do repositorio principal')

    # limpa o destino, preservando o que e da maquina
    guardar_modelos = None
    if (dest / MODELOS).exists():
        guardar_modelos = dest.parent / (dest.name + '_modelos_tmp')
        shutil.rmtree(guardar_modelos, ignore_errors=True)
        shutil.copytree(dest / MODELOS, guardar_modelos)
    if dest.exists():
        for item in dest.iterdir():
            if item.name in PRESERVAR:
                continue
            shutil.rmtree(item) if item.is_dir() else item.unlink()
    dest.mkdir(parents=True, exist_ok=True)

    # skills
    n_sk = 0
    for sk in sorted((RAIZ / '.claude' / 'skills').iterdir()):
        if not sk.is_dir() or sk.name in SKILLS_FORA:
            continue
        shutil.copytree(sk, dest / '.claude' / 'skills' / sk.name,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        n_sk += 1

    for rel in ARQUIVOS:
        copiar(RAIZ / rel, dest / rel)
    for src, dst in MOLDES_PARA.items():
        copiar(MOLDES / src, dest / dst)
    # perfis de cada pessoa (o hook SessionStart carrega pelo usuario do Windows)
    shutil.copytree(MOLDES / 'perfis', dest / 'perfis')

    # timbrado: o que ja estava no destino > o do repositorio principal
    (dest / MODELOS).mkdir(parents=True, exist_ok=True)
    if guardar_modelos:
        shutil.copytree(guardar_modelos, dest / MODELOS, dirs_exist_ok=True)
        shutil.rmtree(guardar_modelos, ignore_errors=True)
    tim_src = RAIZ / MODELOS / 'TIMBRADO.docx'
    if tim_src.exists() and not (dest / MODELOS / 'TIMBRADO.docx').exists():
        copiar(tim_src, dest / MODELOS / 'TIMBRADO.docx')

    # trava: nada do painel pode ter ido junto
    proibidos = ['SISTEMA/frontend', 'SISTEMA/deploy', 'SYNC', 'deploy', 'voz_ia',
                 'SISTEMA/backend/app/main_vps.py', 'SISTEMA/backend/sistema_esc.db']
    vazou = [p for p in proibidos if (dest / p).exists()]
    if vazou:
        sys.exit('ERRO: foi junto o que nao devia: %s' % vazou)

    tem_tim = (dest / MODELOS / 'TIMBRADO.docx').exists()
    print('Kit montado em', dest)
    print('  skills:', n_sk, '(fora:', ', '.join(sorted(SKILLS_FORA)) + ')')
    print('  TIMBRADO.docx:', 'ok' if tem_tim else 'FALTA (copiar da maquina do Thiago)')


if __name__ == '__main__':
    main()
