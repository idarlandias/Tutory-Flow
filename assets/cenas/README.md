# Cenarios do quiz

Modelos em 3D escritos em Python para o Blender (modulo `bpy`, Cycles, sem janela). Feitos
para este app; nenhuma peca veio de fora.

- `kit.py`: as pecas (carro, placa, predio, arvore, semaforo) e a camera, a luz e o ceu.
- `cenas.py`: os nove cenarios. `--noite 0,1` escolhe dia e noite; `--f retrato,largo`, o formato.
- `icones.py`: icones dos temas, semaforos, trofeu, fogo e medalha, com fundo transparente.
- `exportar.py`: passa os PNG para WebP leve em `app/static/cenas/`.

```
pip install bpy pillow
python icones.py
python cenas.py itaitinga,transito --s 56 --o saida
python exportar.py saida
```

Cada cenario grande leva de um a dois minutos sem placa de video.
