# auto-reels

Gera rascunhos de Reels a partir do seu banco de fotos e vídeos: a IA etiqueta o material, escolhe e ordena os shots, e o script monta um edit 9:16 com os cortes caindo na batida da música.

```
banco de fotos ──► index (cores, brilho + tags do Claude)
                      │
música ──► batidas ──► make (seleciona N shots, ordena, Ken Burns, legendas) ──► drafts/
                                                                                  │
                                   você escolhe, posta no app ──► posted (não repete shots)
```

## Instalação

```bash
git clone https://github.com/mumiavini/auto-reels
cd auto-reels
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Pra usar a IA (opcional), defina a chave da API da Anthropic:

```bash
export ANTHROPIC_API_KEY=sk-ant-...     # Windows: set ANTHROPIC_API_KEY=...
```

Sem a chave tudo funciona, só que a seleção é feita por cor/brilho e palavras-chave no nome dos arquivos.

## Uso

**1. Indexar o banco** (rode de novo sempre que adicionar fotos, só processa o que é novo):

```bash
python -m autoreels index ~/Fotos/insta          # só features locais
python -m autoreels index ~/Fotos/insta --ai     # + descrição e tags de clima pelo Claude
```

O índice fica em `~/Fotos/insta/.autoreels/`, junto das fotos.

**2. Gerar rascunhos:**

```bash
# 3 opções de 15 s, cortando no ritmo da música a partir dos 42 s
python -m autoreels make ~/Fotos/insta --music musica.mp3 --start 42 --variants 3

# Claude escolhe e ordena pelo clima, e escreve 3 frases curtas na tela
python -m autoreels make ~/Fotos/insta --music musica.mp3 --start 42 \
    --ai --vibe "fim de tarde melancólico, meio absurdo" --captions 3
```

Cada rascunho vai pra `drafts/<data>_<vibe>_vN/`:

| arquivo | pra quê |
|---|---|
| `reel.mp4` | prévia com a música |
| `reel_silent.mp4` | versão pra postar (sem áudio) |
| `cover.jpg` | capa |
| `plan.json` | shots usados, tempos de corte, BPM, legendas |

**3. Postar:** sobe o `reel_silent.mp4` no app do Instagram e adiciona **a mesma música, começando no mesmo segundo** (`--start`). Assim os cortes continuam no ritmo e a música é a licenciada do Instagram, sem risco de áudio silenciado.

**4. Marcar como usado**, pra não repetir fotos nos próximos:

```bash
python -m autoreels posted drafts/20261207-162843_fim-de-tarde_v2
```

## Opções úteis de `make`

| opção | padrão | |
|---|---|---|
| `--duration` | 15 | duração do reel (s) |
| `--shot` | 0.8 | tempo alvo por shot (s); ajusta quantas batidas por corte |
| `--beats-per-shot` | auto | força N batidas por corte |
| `--order` | flow | sem IA: `flow` (transição suave de cor), `contrast` (saltos), `random` |
| `--variants` | 1 | quantos rascunhos diferentes gerar (não repetem fotos entre si) |
| `--allow-reuse` | — | permite fotos já postadas |
| `--seed` | — | resultado reproduzível |

Modelos usados com `--ai` (dá pra trocar por variável de ambiente): `AUTOREELS_TAG_MODEL` (padrão `claude-haiku-5-5`) e `AUTOREELS_CURATE_MODEL` (padrão `claude-sonnet-5-5`).

## Como funciona

- **`bank.py`**: varre a pasta (jpg, png, webp, heic, mp4, mov), corrige rotação do celular, calcula brilho, saturação e matiz dominante.
- **`ai.py`**: manda uma miniatura de cada foto pro Claude e guarda descrição, tags e "energia" (calmo → caótico). Na curadoria, manda só o catálogo em texto (barato) e pede uma sequência com arco + legendas.
- **`beats.py`**: detecta BPM e batidas com librosa e define os cortes.
- **`render.py`**: zoom lento com pan nas fotos (Ken Burns), trecho do meio nos vídeos, corte pra 1080×1920, legendas com contorno, exporta H.264.

## Próximos passos possíveis

- Puxar fotos direto do Google Drive / Google Photos
- Busca por similaridade com embeddings (CLIP) em vez de tags
- Transições no beat forte (flash, whip) e velocidade variável nos vídeos
- Agendar geração semanal de rascunhos
