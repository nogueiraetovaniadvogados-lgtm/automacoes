"""Transcreve a gravacao da audiencia (mp4/m4a) com faster-whisper, com minuto de cada fala.

Uso:  python transcrever_audiencia.py <gravacao.mp4|m4a> <saida.txt> [modelo]
      modelo: medium (padrao, ~15 min de CPU para 25 min de audio) ou small (mais rapido).
Requer: pip install faster-whisper imageio-ffmpeg numpy   (num venv proprio; nao instalar no .venv do sistema)

A saida tem uma linha por trecho: [mm:ss-mm:ss] texto. O whisper nao identifica quem fala:
quem fala sai da transcricao do Zoom e do contexto (pergunta do juiz -> resposta do depoente).
"""
import subprocess
import sys

import imageio_ffmpeg
import numpy as np
from faster_whisper import WhisperModel


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    midia, saida = sys.argv[1], sys.argv[2]
    modelo = sys.argv[3] if len(sys.argv) > 3 else 'medium'
    bruto = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-i', midia, '-f', 's16le', '-ac', '1',
                            '-ar', '16000', '-'], capture_output=True).stdout
    audio = np.frombuffer(bruto, np.int16).astype(np.float32) / 32768.0
    print('audio: %.1f s' % (len(audio) / 16000), flush=True)
    m = WhisperModel(modelo, device='cpu', compute_type='int8')
    trechos, _ = m.transcribe(audio, language='pt', vad_filter=True, beam_size=5)
    with open(saida, 'w', encoding='utf-8') as f:
        for t in trechos:
            a, b = divmod(int(t.start), 60), divmod(int(t.end), 60)
            linha = '[%02d:%02d-%02d:%02d] %s' % (a[0], a[1], b[0], b[1], t.text.strip())
            print(linha, flush=True)
            f.write(linha + '\n')
    print('FIM', flush=True)


if __name__ == '__main__':
    main()
